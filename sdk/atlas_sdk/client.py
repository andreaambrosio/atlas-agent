"""ATLAS SDK Client for interacting with the trading agent."""

import asyncio
import json
from typing import Any, Callable, Awaitable
from dataclasses import dataclass

import httpx
import websockets

from atlas_sdk.skills import Skill
from atlas_sdk.events import Event, EventType


@dataclass
class AgentStatus:
    """Current agent status."""
    status: str
    wallet_address: str
    skills: list[str]
    action_count: int
    memory_count: int
    net_pnl: float


class AtlasClient:
    """
    Client for interacting with ATLAS trading agent.

    Example:
        client = AtlasClient("http://localhost:8000")

        # Get status
        status = await client.get_status()
        print(f"Agent is {status.status}")

        # Start agent
        await client.start()

        # Execute a skill action
        result = await client.execute_skill("arbitrage", "scan_opportunities")

        # Subscribe to events
        async for event in client.stream_events():
            print(f"Event: {event.type}")
    """

    def __init__(
        self,
        api_url: str = "http://localhost:8000",
        ws_url: str | None = None,
        api_key: str | None = None,
    ):
        self.api_url = api_url.rstrip("/")
        self.ws_url = ws_url or api_url.replace("http", "ws") + "/ws"
        self.api_key = api_key

        self._http_client = httpx.AsyncClient(
            base_url=self.api_url,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            timeout=30,
        )
        self._registered_skills: dict[str, Skill] = {}
        self._event_handlers: dict[EventType, list[Callable]] = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def close(self):
        """Close the client connections."""
        await self._http_client.aclose()

    # === Agent Control ===

    async def get_status(self) -> AgentStatus:
        """Get current agent status."""
        response = await self._http_client.get("/api/v1/agent/status")
        response.raise_for_status()
        data = response.json()

        return AgentStatus(
            status=data["status"],
            wallet_address=data["wallet_address"],
            skills=data["skills"],
            action_count=data["action_count"],
            memory_count=data["memory_count"],
            net_pnl=data.get("net_pnl", 0),
        )

    async def start(self) -> dict:
        """Start the agent."""
        response = await self._http_client.post("/api/v1/agent/start")
        response.raise_for_status()
        return response.json()

    async def stop(self) -> dict:
        """Stop the agent."""
        response = await self._http_client.post("/api/v1/agent/stop")
        response.raise_for_status()
        return response.json()

    async def pause(self) -> dict:
        """Pause the agent."""
        response = await self._http_client.post("/api/v1/agent/pause")
        response.raise_for_status()
        return response.json()

    async def resume(self) -> dict:
        """Resume the agent."""
        response = await self._http_client.post("/api/v1/agent/resume")
        response.raise_for_status()
        return response.json()

    # === Skills ===

    async def list_skills(self) -> list[dict]:
        """List all registered skills."""
        response = await self._http_client.get("/api/v1/skills")
        response.raise_for_status()
        return response.json()["skills"]

    async def get_skill_actions(self, skill_name: str) -> list[str]:
        """Get available actions for a skill."""
        response = await self._http_client.get(f"/api/v1/skills/{skill_name}/actions")
        response.raise_for_status()
        return response.json()["actions"]

    async def execute_skill(
        self,
        skill_name: str,
        action: str,
        params: dict | None = None,
    ) -> dict:
        """Execute a skill action."""
        response = await self._http_client.post(
            f"/api/v1/skills/{skill_name}/execute",
            json={"action": action, "params": params or {}},
        )
        response.raise_for_status()
        return response.json()

    def register_skill(self, skill: Skill):
        """Register a custom skill."""
        self._registered_skills[skill.name] = skill
        # In production, this would also register with the server

    # === Wallet ===

    async def get_balance(self, chain: str = "ethereum") -> dict:
        """Get wallet balances."""
        response = await self._http_client.get(
            "/api/v1/wallet/balance",
            params={"chain": chain},
        )
        response.raise_for_status()
        return response.json()

    async def get_positions(self) -> list[dict]:
        """Get current positions."""
        response = await self._http_client.get("/api/v1/wallet/positions")
        response.raise_for_status()
        return response.json()["positions"]

    # === Metrics ===

    async def get_earnings(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict:
        """Get earnings report."""
        params = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date

        response = await self._http_client.get("/api/v1/metrics/earnings", params=params)
        response.raise_for_status()
        return response.json()

    async def get_actions(self, limit: int = 50) -> list[dict]:
        """Get recent actions."""
        response = await self._http_client.get(
            "/api/v1/agent/actions",
            params={"limit": limit},
        )
        response.raise_for_status()
        return response.json()["actions"]

    # === Streaming ===

    async def stream_events(
        self,
        channels: list[str] | None = None,
    ):
        """
        Stream real-time events from the agent.

        Example:
            async for event in client.stream_events(["trades", "alerts"]):
                print(f"{event.type}: {event.data}")
        """
        url = self.ws_url
        if channels:
            url += f"?channels={','.join(channels)}"

        async with websockets.connect(url) as ws:
            while True:
                message = await ws.recv()
                data = json.loads(message)

                if data.get("type") == "event":
                    event = Event.from_dict(data["event"])
                    yield event

                    # Call registered handlers
                    for handler in self._event_handlers.get(event.type, []):
                        await handler(event)

    def on_event(
        self,
        event_type: EventType,
    ) -> Callable[[Callable], Callable]:
        """
        Decorator to register an event handler.

        Example:
            @client.on_event(EventType.TRADE_CONFIRMED)
            async def handle_trade(event):
                print(f"Trade confirmed: {event.data}")
        """
        def decorator(func: Callable[[Event], Awaitable[None]]):
            if event_type not in self._event_handlers:
                self._event_handlers[event_type] = []
            self._event_handlers[event_type].append(func)
            return func
        return decorator

    # === ML ===

    async def get_prediction(self, context: dict) -> dict:
        """Get ML model prediction for current market state."""
        response = await self._http_client.post(
            "/api/v1/ml/predict",
            json=context,
        )
        response.raise_for_status()
        return response.json()

    async def train_model(self, episodes: int = 100) -> dict:
        """Trigger model training."""
        response = await self._http_client.post(
            "/api/v1/ml/train",
            json={"episodes": episodes},
        )
        response.raise_for_status()
        return response.json()

    # === Backtest ===

    async def run_backtest(
        self,
        strategy: str,
        days: int = 30,
        initial_capital: float = 10000,
    ) -> dict:
        """Run a backtest."""
        response = await self._http_client.post(
            "/api/v1/backtest/run",
            json={
                "strategy": strategy,
                "days": days,
                "initial_capital": initial_capital,
            },
        )
        response.raise_for_status()
        return response.json()
