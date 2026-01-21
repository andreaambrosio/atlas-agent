"""Real-time streaming client for ATLAS SDK."""

import asyncio
import json
from typing import AsyncGenerator, Callable, Awaitable

import websockets
from websockets.exceptions import ConnectionClosed

from atlas_sdk.events import Event, EventType, EventHandler


class StreamingClient:
    """
    Real-time streaming client for ATLAS events.

    Example:
        client = StreamingClient("ws://localhost:8001")

        @client.on(EventType.TRADE_CONFIRMED)
        async def handle_trade(event):
            print(f"Trade: {event.data}")

        await client.connect()
    """

    def __init__(self, ws_url: str = "ws://localhost:8001/ws"):
        self.ws_url = ws_url
        self._handlers: dict[EventType, list[EventHandler]] = {}
        self._ws: websockets.WebSocketClientProtocol | None = None
        self._running = False
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60

    def on(self, event_type: EventType) -> Callable[[EventHandler], EventHandler]:
        """
        Decorator to register an event handler.

        Example:
            @client.on(EventType.OPPORTUNITY_DETECTED)
            async def handle_opportunity(event):
                print(f"Opportunity: {event.data}")
        """
        def decorator(func: EventHandler) -> EventHandler:
            if event_type not in self._handlers:
                self._handlers[event_type] = []
            self._handlers[event_type].append(func)
            return func
        return decorator

    def add_handler(self, event_type: EventType, handler: EventHandler):
        """Add an event handler."""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)

    def remove_handler(self, event_type: EventType, handler: EventHandler):
        """Remove an event handler."""
        if event_type in self._handlers:
            self._handlers[event_type].remove(handler)

    async def connect(self, channels: list[str] | None = None):
        """Connect and start receiving events."""
        self._running = True
        url = self.ws_url
        if channels:
            url += f"?channels={','.join(channels)}"

        while self._running:
            try:
                async with websockets.connect(url) as ws:
                    self._ws = ws
                    self._reconnect_delay = 1  # Reset on successful connect
                    print(f"Connected to {url}")

                    async for message in ws:
                        await self._handle_message(message)

            except ConnectionClosed:
                if self._running:
                    print(f"Connection closed, reconnecting in {self._reconnect_delay}s...")
                    await asyncio.sleep(self._reconnect_delay)
                    self._reconnect_delay = min(
                        self._reconnect_delay * 2,
                        self._max_reconnect_delay
                    )
            except Exception as e:
                if self._running:
                    print(f"Connection error: {e}, reconnecting...")
                    await asyncio.sleep(self._reconnect_delay)

    async def disconnect(self):
        """Disconnect from the server."""
        self._running = False
        if self._ws:
            await self._ws.close()

    async def _handle_message(self, message: str):
        """Handle an incoming message."""
        try:
            data = json.loads(message)

            if data.get("type") == "event":
                event = Event.from_dict(data["event"])
                await self._dispatch_event(event)

            elif data.get("type") == "heartbeat":
                pass  # Heartbeat, ignore

        except json.JSONDecodeError:
            print(f"Invalid JSON: {message}")
        except Exception as e:
            print(f"Error handling message: {e}")

    async def _dispatch_event(self, event: Event):
        """Dispatch event to registered handlers."""
        handlers = self._handlers.get(event.type, [])

        for handler in handlers:
            try:
                await handler(event)
            except Exception as e:
                print(f"Handler error for {event.type}: {e}")

    async def subscribe(self, channels: list[str]):
        """Subscribe to additional channels."""
        if self._ws:
            await self._ws.send(json.dumps({
                "type": "subscribe",
                "channels": channels,
            }))

    async def unsubscribe(self, channels: list[str]):
        """Unsubscribe from channels."""
        if self._ws:
            await self._ws.send(json.dumps({
                "type": "unsubscribe",
                "channels": channels,
            }))

    async def stream(
        self,
        channels: list[str] | None = None,
    ) -> AsyncGenerator[Event, None]:
        """
        Stream events as an async generator.

        Example:
            async for event in client.stream(["trades"]):
                print(event)
        """
        url = self.ws_url
        if channels:
            url += f"?channels={','.join(channels)}"

        async with websockets.connect(url) as ws:
            async for message in ws:
                data = json.loads(message)
                if data.get("type") == "event":
                    yield Event.from_dict(data["event"])
