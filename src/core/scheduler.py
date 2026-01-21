"""Task scheduling for ATLAS agent."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Coroutine

import structlog
from celery import Celery

from src.config import Settings, get_settings

logger = structlog.get_logger()


class TaskPriority(Enum):
    """Task priority levels."""

    LOW = 1
    NORMAL = 2
    HIGH = 3
    CRITICAL = 4


class TaskStatus(Enum):
    """Task execution status."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ScheduledTask:
    """A scheduled task."""

    id: str
    name: str
    skill: str
    action: str
    params: dict[str, Any]
    priority: TaskPriority = TaskPriority.NORMAL
    status: TaskStatus = TaskStatus.PENDING
    scheduled_at: datetime = field(default_factory=datetime.utcnow)
    executed_at: datetime | None = None
    completed_at: datetime | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    retries: int = 0
    max_retries: int = 3

    @property
    def is_overdue(self) -> bool:
        """Check if task is overdue."""
        return datetime.utcnow() > self.scheduled_at and self.status == TaskStatus.PENDING


@dataclass
class RecurringTask:
    """A recurring task configuration."""

    id: str
    name: str
    skill: str
    action: str
    params: dict[str, Any]
    interval_seconds: int
    priority: TaskPriority = TaskPriority.NORMAL
    enabled: bool = True
    last_run: datetime | None = None
    next_run: datetime = field(default_factory=datetime.utcnow)
    run_count: int = 0

    def calculate_next_run(self) -> datetime:
        """Calculate the next run time."""
        return datetime.utcnow() + timedelta(seconds=self.interval_seconds)


class TaskScheduler:
    """Manages task scheduling and execution."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._tasks: dict[str, ScheduledTask] = {}
        self._recurring: dict[str, RecurringTask] = {}
        self._running = False
        self._task_handlers: dict[str, Callable[..., Coroutine]] = {}

        # Initialize Celery for distributed task execution
        self.celery = Celery(
            "atlas",
            broker=self.settings.redis_url,
            backend=self.settings.redis_url,
        )

        # Configure Celery
        self.celery.conf.update(
            task_serializer="json",
            result_serializer="json",
            accept_content=["json"],
            timezone="UTC",
            enable_utc=True,
            task_track_started=True,
            task_time_limit=300,  # 5 minutes max per task
        )

        logger.info("scheduler_initialized")

    def register_handler(
        self,
        skill: str,
        action: str,
        handler: Callable[..., Coroutine],
    ) -> None:
        """Register a handler for a skill/action combination."""
        key = f"{skill}:{action}"
        self._task_handlers[key] = handler
        logger.debug("handler_registered", skill=skill, action=action)

    async def schedule(
        self,
        task_id: str,
        name: str,
        skill: str,
        action: str,
        params: dict[str, Any],
        priority: TaskPriority = TaskPriority.NORMAL,
        delay_seconds: int = 0,
    ) -> ScheduledTask:
        """Schedule a one-time task."""
        scheduled_at = datetime.utcnow() + timedelta(seconds=delay_seconds)

        task = ScheduledTask(
            id=task_id,
            name=name,
            skill=skill,
            action=action,
            params=params,
            priority=priority,
            scheduled_at=scheduled_at,
        )

        self._tasks[task_id] = task
        logger.info(
            "task_scheduled",
            task_id=task_id,
            skill=skill,
            action=action,
            scheduled_at=scheduled_at.isoformat(),
        )

        return task

    async def add_recurring(
        self,
        task_id: str,
        name: str,
        skill: str,
        action: str,
        params: dict[str, Any],
        interval_seconds: int,
        priority: TaskPriority = TaskPriority.NORMAL,
    ) -> RecurringTask:
        """Add a recurring task."""
        task = RecurringTask(
            id=task_id,
            name=name,
            skill=skill,
            action=action,
            params=params,
            interval_seconds=interval_seconds,
            priority=priority,
        )

        self._recurring[task_id] = task
        logger.info(
            "recurring_task_added",
            task_id=task_id,
            skill=skill,
            action=action,
            interval=interval_seconds,
        )

        return task

    async def cancel(self, task_id: str) -> bool:
        """Cancel a scheduled task."""
        if task_id in self._tasks:
            task = self._tasks[task_id]
            if task.status == TaskStatus.PENDING:
                task.status = TaskStatus.CANCELLED
                logger.info("task_cancelled", task_id=task_id)
                return True
        return False

    async def disable_recurring(self, task_id: str) -> bool:
        """Disable a recurring task."""
        if task_id in self._recurring:
            self._recurring[task_id].enabled = False
            logger.info("recurring_task_disabled", task_id=task_id)
            return True
        return False

    async def enable_recurring(self, task_id: str) -> bool:
        """Enable a recurring task."""
        if task_id in self._recurring:
            self._recurring[task_id].enabled = True
            logger.info("recurring_task_enabled", task_id=task_id)
            return True
        return False

    async def _execute_task(self, task: ScheduledTask) -> None:
        """Execute a single task."""
        handler_key = f"{task.skill}:{task.action}"
        handler = self._task_handlers.get(handler_key)

        if not handler:
            task.status = TaskStatus.FAILED
            task.error = f"No handler registered for {handler_key}"
            logger.error("handler_not_found", key=handler_key)
            return

        task.status = TaskStatus.RUNNING
        task.executed_at = datetime.utcnow()

        try:
            result = await handler(**task.params)
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.completed_at = datetime.utcnow()
            logger.info(
                "task_completed",
                task_id=task.id,
                duration=(task.completed_at - task.executed_at).total_seconds(),
            )
        except Exception as e:
            task.retries += 1
            if task.retries >= task.max_retries:
                task.status = TaskStatus.FAILED
                task.error = str(e)
                logger.error("task_failed", task_id=task.id, error=str(e))
            else:
                task.status = TaskStatus.PENDING
                task.scheduled_at = datetime.utcnow() + timedelta(
                    seconds=30 * task.retries
                )
                logger.warning(
                    "task_retry",
                    task_id=task.id,
                    retry=task.retries,
                    next_attempt=task.scheduled_at.isoformat(),
                )

    async def _process_recurring(self) -> None:
        """Process recurring tasks that are due."""
        now = datetime.utcnow()

        for task in self._recurring.values():
            if not task.enabled:
                continue
            if now >= task.next_run:
                # Create a one-time task from the recurring config
                task_id = f"{task.id}_{task.run_count}"
                await self.schedule(
                    task_id=task_id,
                    name=f"{task.name} #{task.run_count}",
                    skill=task.skill,
                    action=task.action,
                    params=task.params,
                    priority=task.priority,
                )

                task.last_run = now
                task.next_run = task.calculate_next_run()
                task.run_count += 1

    async def run(self) -> None:
        """Run the scheduler loop."""
        self._running = True
        logger.info("scheduler_started")

        while self._running:
            try:
                # Process recurring tasks
                await self._process_recurring()

                # Get pending tasks sorted by priority and scheduled time
                pending = [
                    t
                    for t in self._tasks.values()
                    if t.status == TaskStatus.PENDING
                    and datetime.utcnow() >= t.scheduled_at
                ]
                pending.sort(
                    key=lambda t: (-t.priority.value, t.scheduled_at)
                )

                # Execute pending tasks
                for task in pending:
                    await self._execute_task(task)

                # Clean up old completed/failed tasks
                self._cleanup_old_tasks()

                await asyncio.sleep(1)

            except Exception as e:
                logger.error("scheduler_error", error=str(e))
                await asyncio.sleep(5)

    def _cleanup_old_tasks(self, max_age_hours: int = 24) -> None:
        """Remove old completed/failed tasks."""
        cutoff = datetime.utcnow() - timedelta(hours=max_age_hours)
        to_remove = [
            tid
            for tid, task in self._tasks.items()
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)
            and task.completed_at
            and task.completed_at < cutoff
        ]

        for tid in to_remove:
            del self._tasks[tid]

        if to_remove:
            logger.debug("tasks_cleaned", count=len(to_remove))

    async def stop(self) -> None:
        """Stop the scheduler."""
        self._running = False
        logger.info("scheduler_stopped")

    def get_pending_tasks(self) -> list[ScheduledTask]:
        """Get all pending tasks."""
        return [t for t in self._tasks.values() if t.status == TaskStatus.PENDING]

    def get_recurring_tasks(self) -> list[RecurringTask]:
        """Get all recurring tasks."""
        return list(self._recurring.values())

    def get_task(self, task_id: str) -> ScheduledTask | None:
        """Get a specific task by ID."""
        return self._tasks.get(task_id)

    def get_stats(self) -> dict[str, Any]:
        """Get scheduler statistics."""
        status_counts = {status.value: 0 for status in TaskStatus}
        for task in self._tasks.values():
            status_counts[task.status.value] += 1

        return {
            "total_tasks": len(self._tasks),
            "recurring_tasks": len(self._recurring),
            "enabled_recurring": sum(1 for t in self._recurring.values() if t.enabled),
            "status_counts": status_counts,
        }
