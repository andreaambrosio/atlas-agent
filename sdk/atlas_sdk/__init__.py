"""
ATLAS SDK - Build Custom Trading Agents

The ATLAS SDK provides a powerful framework for building autonomous
trading agents with:

- Pluggable skill system
- Built-in MEV protection
- ML strategy optimization
- Real-time event streaming
- Cross-chain support

Quick Start:
    from atlas_sdk import AtlasClient, Skill, Action

    # Connect to ATLAS
    client = AtlasClient("http://localhost:8000")

    # Create a custom skill
    class MyArbitrageSkill(Skill):
        name = "my_arbitrage"
        description = "Custom arbitrage strategy"

        async def find_opportunities(self):
            # Your logic here
            pass

    # Register and run
    client.register_skill(MyArbitrageSkill())
    client.start()
"""

from atlas_sdk.client import AtlasClient
from atlas_sdk.skills import Skill, Action, ActionResult
from atlas_sdk.events import Event, EventType, EventHandler
from atlas_sdk.streaming import StreamingClient
from atlas_sdk.types import (
    Chain,
    Token,
    Trade,
    Opportunity,
    Position,
    PortfolioState,
)

__version__ = "1.0.0"
__all__ = [
    "AtlasClient",
    "Skill",
    "Action",
    "ActionResult",
    "Event",
    "EventType",
    "EventHandler",
    "StreamingClient",
    "Chain",
    "Token",
    "Trade",
    "Opportunity",
    "Position",
    "PortfolioState",
]
