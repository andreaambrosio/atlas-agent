"""Event system for ATLAS SDK."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Awaitable
import json


class EventType(Enum):
    """Event types."""
    # Trading
    OPPORTUNITY_DETECTED = "opportunity.detected"
    TRADE_SUBMITTED = "trade.submitted"
    TRADE_CONFIRMED = "trade.confirmed"
    TRADE_FAILED = "trade.failed"

    # Prices
    PRICE_UPDATE = "price.update"
    SPREAD_ALERT = "spread.alert"
    GAS_UPDATE = "gas.update"

    # Audit
    CONTRACT_SCANNED = "audit.scanned"
    VULNERABILITY_FOUND = "audit.vulnerability"
    BOUNTY_SUBMITTED = "audit.bounty_submitted"

    # Alpha
    WHALE_MOVEMENT = "alpha.whale"
    SIGNAL_GENERATED = "alpha.signal"
    SIGNAL_PUBLISHED = "alpha.published"

    # System
    AGENT_STARTED = "system.agent_started"
    AGENT_STOPPED = "system.agent_stopped"
    ERROR = "system.error"
    HEARTBEAT = "system.heartbeat"

    # ML
    MODEL_UPDATED = "ml.model_updated"
    PREDICTION = "ml.prediction"


@dataclass
class Event:
    """An event from the ATLAS system."""
    id: str
    type: EventType
    data: dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.utcnow)
    source: str = "atlas"
    correlation_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
            "correlation_id": self.correlation_id,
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
        )


EventHandler = Callable[[Event], Awaitable[None]]
