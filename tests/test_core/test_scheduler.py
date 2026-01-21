"""Tests for scheduler module."""

import pytest
from datetime import datetime, timedelta

from src.core.scheduler import (
    TaskScheduler,
    ScheduledTask,
    RecurringTask,
    TaskPriority,
    TaskStatus,
)


class TestTaskScheduler:
    """Tests for TaskScheduler class."""

    @pytest.fixture
    def scheduler(self, test_settings):
        """Create a test scheduler."""
        return TaskScheduler(settings=test_settings)

    @pytest.mark.asyncio
    async def test_schedule_task(self, scheduler):
        """Test scheduling a task."""
        task = await scheduler.schedule(
            task_id="test_1",
            name="Test Task",
            skill="test_skill",
            action="test_action",
            params={"key": "value"},
        )

        assert task.id == "test_1"
        assert task.status == TaskStatus.PENDING
        assert task.skill == "test_skill"

    @pytest.mark.asyncio
    async def test_schedule_with_delay(self, scheduler):
        """Test scheduling a task with delay."""
        task = await scheduler.schedule(
            task_id="test_2",
            name="Delayed Task",
            skill="test_skill",
            action="test_action",
            params={},
            delay_seconds=60,
        )

        assert task.scheduled_at > datetime.utcnow()

    @pytest.mark.asyncio
    async def test_add_recurring_task(self, scheduler):
        """Test adding a recurring task."""
        task = await scheduler.add_recurring(
            task_id="recurring_1",
            name="Recurring Task",
            skill="test_skill",
            action="test_action",
            params={},
            interval_seconds=300,
        )

        assert task.id == "recurring_1"
        assert task.interval_seconds == 300
        assert task.enabled is True

    @pytest.mark.asyncio
    async def test_cancel_task(self, scheduler):
        """Test cancelling a task."""
        await scheduler.schedule(
            task_id="cancel_1",
            name="To Cancel",
            skill="test_skill",
            action="test_action",
            params={},
        )

        result = await scheduler.cancel("cancel_1")
        assert result is True

        task = scheduler.get_task("cancel_1")
        assert task.status == TaskStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_disable_recurring(self, scheduler):
        """Test disabling a recurring task."""
        await scheduler.add_recurring(
            task_id="disable_1",
            name="To Disable",
            skill="test_skill",
            action="test_action",
            params={},
            interval_seconds=60,
        )

        result = await scheduler.disable_recurring("disable_1")
        assert result is True

    def test_get_stats(self, scheduler):
        """Test getting scheduler stats."""
        stats = scheduler.get_stats()

        assert "total_tasks" in stats
        assert "recurring_tasks" in stats
        assert "status_counts" in stats


class TestScheduledTask:
    """Tests for ScheduledTask class."""

    def test_task_creation(self):
        """Test creating a scheduled task."""
        task = ScheduledTask(
            id="task_1",
            name="Test",
            skill="test",
            action="test",
            params={},
        )

        assert task.id == "task_1"
        assert task.status == TaskStatus.PENDING
        assert task.retries == 0

    def test_is_overdue(self):
        """Test overdue detection."""
        task = ScheduledTask(
            id="overdue_1",
            name="Overdue",
            skill="test",
            action="test",
            params={},
            scheduled_at=datetime.utcnow() - timedelta(hours=1),
        )

        assert task.is_overdue is True


class TestRecurringTask:
    """Tests for RecurringTask class."""

    def test_calculate_next_run(self):
        """Test calculating next run time."""
        task = RecurringTask(
            id="rec_1",
            name="Recurring",
            skill="test",
            action="test",
            params={},
            interval_seconds=300,
        )

        next_run = task.calculate_next_run()
        expected = datetime.utcnow() + timedelta(seconds=300)

        # Allow 1 second tolerance
        assert abs((next_run - expected).total_seconds()) < 1
