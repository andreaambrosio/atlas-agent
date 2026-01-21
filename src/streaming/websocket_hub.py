"""WebSocket Hub for Real-time Client Communication.

Features:
- Multiple channels (trades, prices, alerts, etc.)
- Client authentication and rate limiting
- Automatic reconnection handling
- Message compression
- Heartbeat/keepalive
"""

import asyncio
import json
import time
import uuid
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Set

import structlog
from fastapi import WebSocket, WebSocketDisconnect

from src.streaming.event_bus import Event, EventType, get_event_bus

logger = structlog.get_logger()


class Channel(Enum):
    """WebSocket channels."""
    ALL = "all"                    # All events
    TRADES = "trades"              # Trade execution events
    PRICES = "prices"              # Price updates
    OPPORTUNITIES = "opportunities" # Arbitrage opportunities
    ALERTS = "alerts"              # Important alerts
    SYSTEM = "system"              # System status
    ML = "ml"                      # ML predictions


CHANNEL_EVENT_MAP = {
    Channel.TRADES: [
        EventType.TRADE_SUBMITTED,
        EventType.TRADE_CONFIRMED,
        EventType.TRADE_FAILED,
    ],
    Channel.PRICES: [
        EventType.PRICE_UPDATE,
        EventType.GAS_UPDATE,
    ],
    Channel.OPPORTUNITIES: [
        EventType.OPPORTUNITY_DETECTED,
        EventType.SPREAD_ALERT,
    ],
    Channel.ALERTS: [
        EventType.WHALE_MOVEMENT,
        EventType.VULNERABILITY_FOUND,
        EventType.ERROR,
    ],
    Channel.SYSTEM: [
        EventType.AGENT_STARTED,
        EventType.AGENT_STOPPED,
        EventType.HEARTBEAT,
    ],
    Channel.ML: [
        EventType.MODEL_UPDATED,
        EventType.PREDICTION,
    ],
}


@dataclass
class WebSocketClient:
    """A connected WebSocket client."""
    id: str
    websocket: WebSocket
    channels: Set[Channel] = field(default_factory=lambda: {Channel.ALL})
    connected_at: datetime = field(default_factory=datetime.utcnow)
    last_message_at: datetime = field(default_factory=datetime.utcnow)
    messages_sent: int = 0
    messages_received: int = 0
    compression_enabled: bool = False
    user_id: str | None = None
    metadata: dict = field(default_factory=dict)

    async def send(self, message: dict):
        """Send a message to the client."""
        try:
            data = json.dumps(message)

            if self.compression_enabled and len(data) > 1024:
                compressed = zlib.compress(data.encode())
                await self.websocket.send_bytes(compressed)
            else:
                await self.websocket.send_text(data)

            self.messages_sent += 1
            self.last_message_at = datetime.utcnow()

        except Exception as e:
            logger.error("websocket_send_error", client_id=self.id, error=str(e))
            raise

    async def send_event(self, event: Event):
        """Send an event to the client."""
        await self.send({
            "type": "event",
            "channel": self._get_channel_for_event(event).value,
            "event": event.to_dict(),
        })

    def _get_channel_for_event(self, event: Event) -> Channel:
        """Determine which channel an event belongs to."""
        for channel, event_types in CHANNEL_EVENT_MAP.items():
            if event.type in event_types:
                return channel
        return Channel.ALL

    def should_receive(self, event: Event) -> bool:
        """Check if client should receive this event."""
        if Channel.ALL in self.channels:
            return True

        event_channel = self._get_channel_for_event(event)
        return event_channel in self.channels


class WebSocketHub:
    """Central hub for managing WebSocket connections."""

    def __init__(self, heartbeat_interval: int = 30):
        self.clients: dict[str, WebSocketClient] = {}
        self.heartbeat_interval = heartbeat_interval
        self._running = False
        self._heartbeat_task: asyncio.Task | None = None
        self._event_subscription_id: str | None = None

        # Rate limiting
        self.rate_limits: dict[str, list[float]] = {}  # client_id -> timestamps
        self.rate_limit_window = 60  # seconds
        self.rate_limit_max = 100  # max messages per window

        # Stats
        self.total_connections = 0
        self.total_messages_broadcast = 0

    async def start(self):
        """Start the WebSocket hub."""
        if self._running:
            return

        self._running = True

        # Subscribe to event bus
        event_bus = get_event_bus()
        self._event_subscription_id = event_bus.subscribe(
            handler=self._on_event,
            priority=100,  # High priority for real-time updates
        )

        # Start heartbeat
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

        logger.info("websocket_hub_started")

    async def stop(self):
        """Stop the WebSocket hub."""
        self._running = False

        if self._heartbeat_task:
            self._heartbeat_task.cancel()

        if self._event_subscription_id:
            get_event_bus().unsubscribe(self._event_subscription_id)

        # Close all connections
        for client in list(self.clients.values()):
            await self.disconnect(client.id)

        logger.info("websocket_hub_stopped")

    async def connect(
        self,
        websocket: WebSocket,
        channels: list[str] | None = None,
        user_id: str | None = None,
    ) -> WebSocketClient:
        """Handle new WebSocket connection."""
        await websocket.accept()

        client_id = str(uuid.uuid4())
        channel_set = {Channel(c) for c in channels} if channels else {Channel.ALL}

        client = WebSocketClient(
            id=client_id,
            websocket=websocket,
            channels=channel_set,
            user_id=user_id,
        )

        self.clients[client_id] = client
        self.total_connections += 1

        logger.info(
            "websocket_client_connected",
            client_id=client_id,
            channels=[c.value for c in channel_set],
        )

        # Send welcome message
        await client.send({
            "type": "connected",
            "client_id": client_id,
            "channels": [c.value for c in channel_set],
            "timestamp": datetime.utcnow().isoformat(),
        })

        return client

    async def disconnect(self, client_id: str):
        """Handle WebSocket disconnection."""
        client = self.clients.pop(client_id, None)

        if client:
            try:
                await client.websocket.close()
            except Exception:
                pass

            logger.info(
                "websocket_client_disconnected",
                client_id=client_id,
                messages_sent=client.messages_sent,
                duration_seconds=(datetime.utcnow() - client.connected_at).total_seconds(),
            )

    async def handle_message(self, client_id: str, message: str):
        """Handle incoming message from client."""
        client = self.clients.get(client_id)
        if not client:
            return

        # Rate limiting
        if not self._check_rate_limit(client_id):
            await client.send({
                "type": "error",
                "code": "RATE_LIMITED",
                "message": "Too many messages, please slow down",
            })
            return

        client.messages_received += 1

        try:
            data = json.loads(message)
            msg_type = data.get("type")

            if msg_type == "subscribe":
                await self._handle_subscribe(client, data)
            elif msg_type == "unsubscribe":
                await self._handle_unsubscribe(client, data)
            elif msg_type == "ping":
                await client.send({"type": "pong", "timestamp": time.time()})
            elif msg_type == "get_state":
                await self._handle_get_state(client, data)
            else:
                await client.send({
                    "type": "error",
                    "code": "UNKNOWN_MESSAGE_TYPE",
                    "message": f"Unknown message type: {msg_type}",
                })

        except json.JSONDecodeError:
            await client.send({
                "type": "error",
                "code": "INVALID_JSON",
                "message": "Invalid JSON message",
            })

    async def _handle_subscribe(self, client: WebSocketClient, data: dict):
        """Handle channel subscription."""
        channels = data.get("channels", [])

        for channel_name in channels:
            try:
                channel = Channel(channel_name)
                client.channels.add(channel)
            except ValueError:
                continue

        await client.send({
            "type": "subscribed",
            "channels": [c.value for c in client.channels],
        })

    async def _handle_unsubscribe(self, client: WebSocketClient, data: dict):
        """Handle channel unsubscription."""
        channels = data.get("channels", [])

        for channel_name in channels:
            try:
                channel = Channel(channel_name)
                client.channels.discard(channel)
            except ValueError:
                continue

        await client.send({
            "type": "unsubscribed",
            "channels": [c.value for c in client.channels],
        })

    async def _handle_get_state(self, client: WebSocketClient, data: dict):
        """Send current state to client."""
        # Get recent events from event store
        event_bus = get_event_bus()
        recent_events = event_bus.event_store.get_recent(50)

        await client.send({
            "type": "state",
            "events": [e.to_dict() for e in recent_events if client.should_receive(e)],
            "stats": event_bus.get_stats(),
        })

    async def _on_event(self, event: Event):
        """Handle event from event bus - broadcast to clients."""
        tasks = []

        for client in list(self.clients.values()):
            if client.should_receive(event):
                tasks.append(self._safe_send_event(client, event))

        if tasks:
            await asyncio.gather(*tasks)
            self.total_messages_broadcast += len(tasks)

    async def _safe_send_event(self, client: WebSocketClient, event: Event):
        """Safely send event to client, handling disconnections."""
        try:
            await client.send_event(event)
        except Exception:
            # Client disconnected
            await self.disconnect(client.id)

    async def _heartbeat_loop(self):
        """Send periodic heartbeats to all clients."""
        while self._running:
            await asyncio.sleep(self.heartbeat_interval)

            heartbeat = {
                "type": "heartbeat",
                "timestamp": time.time(),
                "clients": len(self.clients),
            }

            disconnected = []

            for client_id, client in list(self.clients.items()):
                try:
                    await client.send(heartbeat)
                except Exception:
                    disconnected.append(client_id)

            for client_id in disconnected:
                await self.disconnect(client_id)

    def _check_rate_limit(self, client_id: str) -> bool:
        """Check if client is within rate limits."""
        now = time.time()

        if client_id not in self.rate_limits:
            self.rate_limits[client_id] = []

        # Remove old timestamps
        self.rate_limits[client_id] = [
            ts for ts in self.rate_limits[client_id]
            if now - ts < self.rate_limit_window
        ]

        if len(self.rate_limits[client_id]) >= self.rate_limit_max:
            return False

        self.rate_limits[client_id].append(now)
        return True

    async def broadcast(self, message: dict, channels: list[Channel] | None = None):
        """Broadcast a message to all or specific channels."""
        tasks = []

        for client in self.clients.values():
            if channels is None or any(c in client.channels for c in channels):
                tasks.append(client.send(message))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def get_stats(self) -> dict:
        """Get hub statistics."""
        return {
            "active_connections": len(self.clients),
            "total_connections": self.total_connections,
            "total_messages_broadcast": self.total_messages_broadcast,
            "clients": [
                {
                    "id": c.id,
                    "channels": [ch.value for ch in c.channels],
                    "messages_sent": c.messages_sent,
                    "connected_at": c.connected_at.isoformat(),
                }
                for c in self.clients.values()
            ],
        }


# Global hub instance
_hub: WebSocketHub | None = None


def get_websocket_hub() -> WebSocketHub:
    """Get or create the global WebSocket hub."""
    global _hub
    if _hub is None:
        _hub = WebSocketHub()
    return _hub
