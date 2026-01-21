"""Real-time Event Streaming System.

Enterprise-grade event bus with:
- Pub/Sub pattern with topic filtering
- WebSocket broadcasting
- Event persistence and replay
- Backpressure handling
- Dead letter queue
"""

import asyncio
import json
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Awaitable
import weakref

import structlog

logger = structlog.get_logger()


class EventType(Enum):
    """System event types."""
    # Trading events
    OPPORTUNITY_DETECTED = "opportunity.detected"
    TRADE_SUBMITTED = "trade.submitted"
    TRADE_CONFIRMED = "trade.confirmed"
    TRADE_FAILED = "trade.failed"

    # Price events
    PRICE_UPDATE = "price.update"
    SPREAD_ALERT = "spread.alert"
    GAS_UPDATE = "gas.update"

    # Audit events
    CONTRACT_SCANNED = "audit.scanned"
    VULNERABILITY_FOUND = "audit.vulnerability"
    BOUNTY_SUBMITTED = "audit.bounty_submitted"

    # Alpha events
    WHALE_MOVEMENT = "alpha.whale"
    SIGNAL_GENERATED = "alpha.signal"
    SIGNAL_PUBLISHED = "alpha.published"

    # System events
    AGENT_STARTED = "system.agent_started"
    AGENT_STOPPED = "system.agent_stopped"
    ERROR = "system.error"
    HEARTBEAT = "system.heartbeat"

    # ML events
    MODEL_UPDATED = "ml.model_updated"
    PREDICTION = "ml.prediction"


@dataclass
class Event:
    """A system event."""
    id: str
    type: EventType
    data: dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.utcnow)
    source: str = "atlas"
    correlation_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
            "correlation_id": self.correlation_id,
            "metadata": self.metadata,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        return cls(
            id=data["id"],
            type=EventType(data["type"]),
            data=data["data"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            source=data.get("source", "atlas"),
            correlation_id=data.get("correlation_id"),
            metadata=data.get("metadata", {}),
        )


EventHandler = Callable[[Event], Awaitable[None]]


class Subscription:
    """A subscription to events."""

    def __init__(
        self,
        handler: EventHandler,
        event_types: list[EventType] | None = None,
        filter_fn: Callable[[Event], bool] | None = None,
        priority: int = 0,
    ):
        self.id = str(uuid.uuid4())
        self.handler = handler
        self.event_types = set(event_types) if event_types else None
        self.filter_fn = filter_fn
        self.priority = priority
        self.created_at = datetime.utcnow()
        self.events_processed = 0
        self.errors = 0
        self.last_event_at: datetime | None = None

    def matches(self, event: Event) -> bool:
        """Check if subscription matches event."""
        if self.event_types and event.type not in self.event_types:
            return False

        if self.filter_fn and not self.filter_fn(event):
            return False

        return True


class EventStore:
    """Persistent event store for replay and auditing."""

    def __init__(self, max_events: int = 100000):
        self.events: list[Event] = []
        self.max_events = max_events
        self.events_by_type: dict[EventType, list[Event]] = defaultdict(list)
        self.events_by_correlation: dict[str, list[Event]] = defaultdict(list)

    def store(self, event: Event):
        """Store an event."""
        self.events.append(event)
        self.events_by_type[event.type].append(event)

        if event.correlation_id:
            self.events_by_correlation[event.correlation_id].append(event)

        # Trim if over capacity
        if len(self.events) > self.max_events:
            oldest = self.events.pop(0)
            self.events_by_type[oldest.type].remove(oldest)

    def get_recent(self, n: int = 100) -> list[Event]:
        """Get N most recent events."""
        return self.events[-n:]

    def get_by_type(self, event_type: EventType, n: int = 100) -> list[Event]:
        """Get events by type."""
        return self.events_by_type[event_type][-n:]

    def get_by_correlation(self, correlation_id: str) -> list[Event]:
        """Get all events with same correlation ID (trace a transaction)."""
        return self.events_by_correlation.get(correlation_id, [])

    def replay(
        self,
        since: datetime | None = None,
        event_types: list[EventType] | None = None,
    ) -> list[Event]:
        """Replay events for recovery."""
        events = self.events

        if since:
            events = [e for e in events if e.timestamp >= since]

        if event_types:
            type_set = set(event_types)
            events = [e for e in events if e.type in type_set]

        return events


class DeadLetterQueue:
    """Queue for failed event processing."""

    def __init__(self, max_size: int = 10000):
        self.queue: list[tuple[Event, str, datetime]] = []
        self.max_size = max_size

    def add(self, event: Event, error: str):
        """Add a failed event."""
        self.queue.append((event, error, datetime.utcnow()))

        if len(self.queue) > self.max_size:
            self.queue.pop(0)

    def get_failed(self, n: int = 100) -> list[dict]:
        """Get failed events."""
        return [
            {"event": e.to_dict(), "error": err, "failed_at": ts.isoformat()}
            for e, err, ts in self.queue[-n:]
        ]

    def retry(self, event_id: str) -> Event | None:
        """Get event for retry."""
        for i, (event, _, _) in enumerate(self.queue):
            if event.id == event_id:
                self.queue.pop(i)
                return event
        return None


class EventBus:
    """Central event bus for the system."""

    def __init__(self, max_queue_size: int = 10000):
        self.subscriptions: list[Subscription] = []
        self.event_store = EventStore()
        self.dlq = DeadLetterQueue()

        self._queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=max_queue_size)
        self._running = False
        self._processor_task: asyncio.Task | None = None

        # Metrics
        self.events_published = 0
        self.events_processed = 0
        self.events_failed = 0
        self.processing_times: list[float] = []

        logger.info("event_bus_initialized")

    async def start(self):
        """Start the event processor."""
        if self._running:
            return

        self._running = True
        self._processor_task = asyncio.create_task(self._process_events())
        logger.info("event_bus_started")

    async def stop(self):
        """Stop the event processor."""
        self._running = False

        if self._processor_task:
            self._processor_task.cancel()
            try:
                await self._processor_task
            except asyncio.CancelledError:
                pass

        logger.info("event_bus_stopped", events_processed=self.events_processed)

    def subscribe(
        self,
        handler: EventHandler,
        event_types: list[EventType] | None = None,
        filter_fn: Callable[[Event], bool] | None = None,
        priority: int = 0,
    ) -> str:
        """Subscribe to events."""
        subscription = Subscription(
            handler=handler,
            event_types=event_types,
            filter_fn=filter_fn,
            priority=priority,
        )

        self.subscriptions.append(subscription)
        self.subscriptions.sort(key=lambda s: -s.priority)  # Higher priority first

        logger.debug(
            "subscription_added",
            subscription_id=subscription.id,
            event_types=[et.value for et in event_types] if event_types else "all",
        )

        return subscription.id

    def unsubscribe(self, subscription_id: str):
        """Unsubscribe from events."""
        self.subscriptions = [s for s in self.subscriptions if s.id != subscription_id]

    async def publish(self, event: Event):
        """Publish an event."""
        self.events_published += 1
        self.event_store.store(event)

        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            logger.warning("event_queue_full", event_type=event.type.value)
            self.dlq.add(event, "Queue full")

    async def emit(
        self,
        event_type: EventType,
        data: dict[str, Any],
        correlation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Event:
        """Convenience method to create and publish an event."""
        event = Event(
            id=str(uuid.uuid4()),
            type=event_type,
            data=data,
            correlation_id=correlation_id,
            metadata=metadata or {},
        )
        await self.publish(event)
        return event

    async def _process_events(self):
        """Main event processing loop."""
        while self._running:
            try:
                event = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            start_time = time.time()

            # Find matching subscriptions
            matching_subs = [s for s in self.subscriptions if s.matches(event)]

            # Process in parallel
            tasks = []
            for sub in matching_subs:
                tasks.append(self._handle_event(sub, event))

            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

            self.events_processed += 1
            processing_time = time.time() - start_time
            self.processing_times.append(processing_time)

            # Keep only last 1000 times
            if len(self.processing_times) > 1000:
                self.processing_times = self.processing_times[-1000:]

    async def _handle_event(self, subscription: Subscription, event: Event):
        """Handle event for a single subscription."""
        try:
            await subscription.handler(event)
            subscription.events_processed += 1
            subscription.last_event_at = datetime.utcnow()

        except Exception as e:
            subscription.errors += 1
            self.events_failed += 1
            self.dlq.add(event, str(e))

            logger.error(
                "event_handler_error",
                subscription_id=subscription.id,
                event_type=event.type.value,
                error=str(e),
            )

    def get_stats(self) -> dict:
        """Get event bus statistics."""
        avg_processing_time = (
            sum(self.processing_times) / len(self.processing_times)
            if self.processing_times
            else 0
        )

        return {
            "events_published": self.events_published,
            "events_processed": self.events_processed,
            "events_failed": self.events_failed,
            "queue_size": self._queue.qsize(),
            "subscriptions": len(self.subscriptions),
            "avg_processing_time_ms": avg_processing_time * 1000,
            "dlq_size": len(self.dlq.queue),
            "running": self._running,
        }


# Global event bus instance
_event_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    """Get or create the global event bus."""
    global _event_bus
    if _event_bus is None:
        _event_bus = EventBus()
    return _event_bus
