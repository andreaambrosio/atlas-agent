"""WebSocket handler for real-time updates."""

import asyncio
import json
from datetime import datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
import structlog

logger = structlog.get_logger()


class ConnectionManager:
    """Manages WebSocket connections."""

    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self._broadcast_queue: asyncio.Queue = asyncio.Queue()
        self._running = False

    async def connect(self, websocket: WebSocket) -> None:
        """Accept a new WebSocket connection."""
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("websocket_connected", total=len(self.active_connections))

        # Send welcome message
        await websocket.send_json({
            "type": "connected",
            "message": "Connected to ATLAS agent",
            "timestamp": datetime.utcnow().isoformat(),
        })

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection."""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info("websocket_disconnected", total=len(self.active_connections))

    async def send_personal_message(
        self,
        message: dict[str, Any],
        websocket: WebSocket,
    ) -> None:
        """Send a message to a specific client."""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error("websocket_send_error", error=str(e))

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Broadcast a message to all connected clients."""
        if not self.active_connections:
            return

        # Add timestamp if not present
        if "timestamp" not in message:
            message["timestamp"] = datetime.utcnow().isoformat()

        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)

        # Remove disconnected clients
        for conn in disconnected:
            self.disconnect(conn)

    async def broadcast_action(
        self,
        skill: str,
        action: str,
        result: dict[str, Any],
        success: bool,
    ) -> None:
        """Broadcast an action event."""
        await self.broadcast({
            "type": "action",
            "skill": skill,
            "action": action,
            "result": result,
            "success": success,
        })

    async def broadcast_status(
        self,
        status: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Broadcast a status update."""
        await self.broadcast({
            "type": "status",
            "status": status,
            "details": details or {},
        })

    async def broadcast_signal(self, signal: dict[str, Any]) -> None:
        """Broadcast an alpha signal."""
        await self.broadcast({
            "type": "signal",
            "signal": signal,
        })

    async def broadcast_opportunity(self, opportunity: dict[str, Any]) -> None:
        """Broadcast an arbitrage opportunity."""
        await self.broadcast({
            "type": "opportunity",
            "opportunity": opportunity,
        })

    async def broadcast_error(self, error: str, context: str = "") -> None:
        """Broadcast an error."""
        await self.broadcast({
            "type": "error",
            "error": error,
            "context": context,
        })

    def get_connection_count(self) -> int:
        """Get the number of active connections."""
        return len(self.active_connections)


# Global connection manager
manager = ConnectionManager()


async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint handler."""
    await manager.connect(websocket)

    try:
        while True:
            # Receive messages from client
            data = await websocket.receive_text()

            try:
                message = json.loads(data)
                message_type = message.get("type")

                if message_type == "ping":
                    await manager.send_personal_message(
                        {"type": "pong", "timestamp": datetime.utcnow().isoformat()},
                        websocket,
                    )
                elif message_type == "subscribe":
                    # Handle subscription requests (future enhancement)
                    await manager.send_personal_message(
                        {"type": "subscribed", "channels": message.get("channels", [])},
                        websocket,
                    )
                else:
                    await manager.send_personal_message(
                        {"type": "error", "message": f"Unknown message type: {message_type}"},
                        websocket,
                    )

            except json.JSONDecodeError:
                await manager.send_personal_message(
                    {"type": "error", "message": "Invalid JSON"},
                    websocket,
                )

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error("websocket_error", error=str(e))
        manager.disconnect(websocket)
