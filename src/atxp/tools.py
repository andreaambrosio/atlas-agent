"""ATXP Paid Tool Registry - Register and manage paid ATLAS tools.

Provides a unified registry for all monetizable ATLAS capabilities,
making them available as paid MCP tools.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Awaitable
from enum import Enum

import structlog

from src.atxp.server import ATXPServer, ToolPricing, PricingTier

logger = structlog.get_logger()


@dataclass
class PaidTool:
    """A paid tool registration."""
    name: str
    handler: Callable[..., Awaitable[Any]]
    price: Decimal
    currency: str = "USD"
    tier: PricingTier = PricingTier.BASIC
    description: str = ""
    category: str = "general"
    rate_limit: int = 100  # calls per minute
    enabled: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)

    # Usage tracking
    total_calls: int = 0
    total_revenue: Decimal = field(default_factory=lambda: Decimal("0"))


class ToolCategory(Enum):
    """Categories for ATLAS tools."""
    SECURITY = "security"
    TRADING = "trading"
    ANALYTICS = "analytics"
    DATA = "data"
    INFRASTRUCTURE = "infrastructure"


class PaidToolRegistry:
    """
    Registry for all paid ATLAS tools.

    Example:
        registry = PaidToolRegistry()

        @registry.register(
            price=5.00,
            category=ToolCategory.SECURITY,
            description="Comprehensive smart contract audit"
        )
        async def audit_contract(address: str, chain: str = "ethereum"):
            return await atlas.skills.auditor.scan(address, chain)

        # Mount on ATXP server
        registry.mount(atxp_server)
    """

    def __init__(self):
        self._tools: dict[str, PaidTool] = {}
        self._categories: dict[str, list[str]] = {}

    def register(
        self,
        price: float | Decimal = 0,
        currency: str = "USD",
        tier: PricingTier = PricingTier.BASIC,
        description: str = "",
        category: ToolCategory | str = ToolCategory.TRADING,
        rate_limit: int = 100,
    ):
        """
        Decorator to register a paid tool.

        Example:
            @registry.register(price=5.00, description="Audit contract")
            async def audit_contract(address: str):
                ...
        """
        def decorator(func: Callable) -> Callable:
            tool_name = func.__name__
            cat_name = category.value if isinstance(category, ToolCategory) else category

            tool = PaidTool(
                name=tool_name,
                handler=func,
                price=Decimal(str(price)),
                currency=currency,
                tier=tier,
                description=description or func.__doc__ or "",
                category=cat_name,
                rate_limit=rate_limit,
            )

            self._tools[tool_name] = tool

            # Track by category
            if cat_name not in self._categories:
                self._categories[cat_name] = []
            self._categories[cat_name].append(tool_name)

            logger.info(
                "paid_tool_registered",
                tool=tool_name,
                price=price,
                category=cat_name,
            )

            return func

        return decorator

    def get_tool(self, name: str) -> PaidTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self, category: str | None = None) -> list[PaidTool]:
        """List all tools, optionally filtered by category."""
        if category:
            tool_names = self._categories.get(category, [])
            return [self._tools[name] for name in tool_names]
        return list(self._tools.values())

    def get_catalog(self) -> dict:
        """Get full tool catalog for discovery."""
        return {
            "tools": [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "category": tool.category,
                    "pricing": {
                        "price": float(tool.price),
                        "currency": tool.currency,
                        "tier": tool.tier.value,
                    },
                }
                for tool in self._tools.values()
                if tool.enabled
            ],
            "categories": list(self._categories.keys()),
            "total_tools": len(self._tools),
        }

    def mount(self, server: ATXPServer):
        """Mount all registered tools on an ATXP server."""
        for tool in self._tools.values():
            if not tool.enabled:
                continue

            # Register with server
            server.tool(
                price=tool.price,
                currency=tool.currency,
                description=tool.description,
                tier=tool.tier,
                rate_limit=tool.rate_limit,
            )(tool.handler)

        logger.info(
            "tools_mounted_on_server",
            count=len(self._tools),
            categories=list(self._categories.keys()),
        )


# Global registry instance
_global_registry = PaidToolRegistry()


def get_tool_registry() -> PaidToolRegistry:
    """Get the global tool registry."""
    return _global_registry


# Pre-register standard ATLAS tools
def register_atlas_tools(registry: PaidToolRegistry | None = None):
    """Register all standard ATLAS tools with pricing."""
    reg = registry or _global_registry

    # These would import actual skill implementations
    # For now, define placeholders that skills would implement

    @reg.register(
        price=5.00,
        tier=PricingTier.PREMIUM,
        category=ToolCategory.SECURITY,
        description="Comprehensive smart contract security audit with vulnerability detection",
    )
    async def audit_contract(address: str, chain: str = "ethereum") -> dict:
        """Full security audit of a smart contract."""
        # Would call: atlas.skills.auditor.scan(address, chain)
        return {"status": "placeholder", "tool": "audit_contract"}

    @reg.register(
        price=1.00,
        tier=PricingTier.STANDARD,
        category=ToolCategory.SECURITY,
        description="Quick security scan for common vulnerabilities",
    )
    async def quick_scan(address: str, chain: str = "ethereum") -> dict:
        """Quick vulnerability scan."""
        return {"status": "placeholder", "tool": "quick_scan"}

    @reg.register(
        price=1.00,
        tier=PricingTier.STANDARD,
        category=ToolCategory.ANALYTICS,
        description="AI-generated trading signal for a token",
    )
    async def get_alpha_signal(token: str, timeframe: str = "1h") -> dict:
        """Generate alpha signal for a token."""
        # Would call: atlas.skills.alpha.generate(token, timeframe)
        return {"status": "placeholder", "tool": "get_alpha_signal"}

    @reg.register(
        price=0.25,
        tier=PricingTier.BASIC,
        category=ToolCategory.ANALYTICS,
        description="Real-time whale movement alert",
    )
    async def whale_alert(token: str, min_value_usd: float = 100000) -> dict:
        """Track whale movements for a token."""
        return {"status": "placeholder", "tool": "whale_alert"}

    @reg.register(
        price=0.50,
        tier=PricingTier.BASIC,
        category=ToolCategory.TRADING,
        description="Find arbitrage opportunity between DEXes",
    )
    async def find_arbitrage(
        token_in: str,
        token_out: str,
        amount: float,
        chains: list[str] | None = None,
    ) -> dict:
        """Find arbitrage opportunities."""
        # Would call: atlas.skills.arbitrage.scan(...)
        return {"status": "placeholder", "tool": "find_arbitrage"}

    @reg.register(
        price=2.00,
        tier=PricingTier.STANDARD,
        category=ToolCategory.TRADING,
        description="Cross-chain arbitrage opportunity detection",
    )
    async def cross_chain_arbitrage(
        token: str,
        amount: float,
        source_chain: str = "ethereum",
    ) -> dict:
        """Find cross-chain arbitrage via bridges."""
        return {"status": "placeholder", "tool": "cross_chain_arbitrage"}

    @reg.register(
        price=0.01,
        tier=PricingTier.BASIC,
        category=ToolCategory.DATA,
        description="Real-time price feed for a token",
    )
    async def get_price(token: str, chain: str = "ethereum") -> dict:
        """Get current token price."""
        return {"status": "placeholder", "tool": "get_price"}

    @reg.register(
        price=0.10,
        tier=PricingTier.BASIC,
        category=ToolCategory.DATA,
        description="Token holder analysis and distribution",
    )
    async def holder_analysis(token: str, chain: str = "ethereum") -> dict:
        """Analyze token holder distribution."""
        return {"status": "placeholder", "tool": "holder_analysis"}

    @reg.register(
        price=3.00,
        tier=PricingTier.STANDARD,
        category=ToolCategory.INFRASTRUCTURE,
        description="MEV-protected transaction submission via Flashbots",
    )
    async def submit_protected_tx(
        tx_data: dict,
        target_block: int | None = None,
    ) -> dict:
        """Submit MEV-protected transaction."""
        return {"status": "placeholder", "tool": "submit_protected_tx"}

    logger.info("atlas_tools_registered", count=len(reg._tools))
    return reg
