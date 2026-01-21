"""ATXP Server - Monetize ATLAS capabilities as paid MCP tools.

Enables ATLAS to sell its services:
- Contract auditing ($5/scan)
- Alpha signals ($1/signal)
- Arbitrage opportunities ($0.50/opportunity)
- Whale alerts ($0.25/alert)
"""

import asyncio
import functools
import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, Awaitable

import structlog
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logger = structlog.get_logger()


class PricingTier(Enum):
    """Pricing tiers for tools."""
    FREE = "free"
    BASIC = "basic"      # $0.10 - $1.00
    STANDARD = "standard"  # $1.00 - $5.00
    PREMIUM = "premium"    # $5.00 - $25.00
    ENTERPRISE = "enterprise"  # Custom pricing


@dataclass
class ToolPricing:
    """Pricing configuration for a tool."""
    price: Decimal
    currency: str = "USD"
    tier: PricingTier = PricingTier.BASIC
    free_calls_per_day: int = 0
    volume_discounts: dict[int, float] = field(default_factory=dict)  # calls -> discount %


@dataclass
class PaymentRequest:
    """Incoming payment for a tool call."""
    from_address: str
    amount: Decimal
    currency: str
    nonce: str
    signature: str
    timestamp: int


@dataclass
class ToolRevenue:
    """Revenue tracking for a tool."""
    tool_name: str
    total_calls: int = 0
    paid_calls: int = 0
    total_revenue: Decimal = Decimal("0")
    unique_callers: set = field(default_factory=set)
    last_call_at: datetime | None = None


class PaymentVerifier:
    """Verifies incoming payments."""

    def __init__(self, accepted_currencies: list[str] = None):
        self.accepted_currencies = accepted_currencies or ["USD", "ETH", "USDC"]

    def verify_signature(self, payment: PaymentRequest, tool_name: str, server_url: str) -> bool:
        """Verify payment signature."""
        # Reconstruct message that should have been signed
        message = json.dumps({
            "type": "atxp_payment",
            "version": "1.0",
            "from": payment.from_address,
            "to": server_url,
            "tool": tool_name,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "nonce": payment.nonce,
            "timestamp": payment.timestamp,
        }, sort_keys=True)

        # In production, verify with eth_account or ATXP SDK
        # For now, basic validation
        expected_hash = hashlib.sha256(message.encode()).hexdigest()

        # Accept if signature looks valid (in production, do real verification)
        return len(payment.signature) >= 64

    def verify_amount(self, payment: PaymentRequest, required: Decimal) -> bool:
        """Verify payment amount meets requirement."""
        return payment.amount >= required

    def verify_timestamp(self, payment: PaymentRequest, max_age_seconds: int = 300) -> bool:
        """Verify payment timestamp is recent."""
        now = int(time.time())
        return abs(now - payment.timestamp) <= max_age_seconds


class PaymentError(Exception):
    """Payment verification failed."""
    pass


def require_payment(
    amount: Decimal | float,
    currency: str = "USD",
    allow_free_tier: bool = False,
):
    """
    Decorator/context manager to require payment before tool execution.

    Usage as decorator:
        @require_payment(amount=5.00)
        async def audit_contract(address: str):
            ...

    Usage in function:
        async def audit_contract(address: str, payment: PaymentRequest):
            require_payment(amount=5.00).verify(payment)
            ...
    """
    return PaymentRequirement(
        amount=Decimal(str(amount)),
        currency=currency,
        allow_free_tier=allow_free_tier,
    )


class PaymentRequirement:
    """Payment requirement for a tool."""

    def __init__(
        self,
        amount: Decimal,
        currency: str = "USD",
        allow_free_tier: bool = False,
    ):
        self.amount = amount
        self.currency = currency
        self.allow_free_tier = allow_free_tier
        self.verifier = PaymentVerifier()

    def verify(self, payment: PaymentRequest, tool_name: str, server_url: str):
        """Verify a payment meets requirements."""
        if not self.verifier.verify_signature(payment, tool_name, server_url):
            raise PaymentError("Invalid payment signature")

        if not self.verifier.verify_amount(payment, self.amount):
            raise PaymentError(
                f"Insufficient payment: {payment.amount} < {self.amount} {self.currency}"
            )

        if not self.verifier.verify_timestamp(payment):
            raise PaymentError("Payment timestamp expired")

        return True

    def __call__(self, func: Callable) -> Callable:
        """Use as decorator."""
        @functools.wraps(func)
        async def wrapper(*args, payment: PaymentRequest = None, **kwargs):
            if payment:
                self.verify(payment, func.__name__, "")
            elif not self.allow_free_tier:
                raise PaymentError("Payment required")

            return await func(*args, **kwargs)

        # Store pricing info on function
        wrapper._atxp_pricing = ToolPricing(
            price=self.amount,
            currency=self.currency,
        )

        return wrapper


class ATXPServer:
    """
    ATXP Server for monetizing ATLAS capabilities.

    Example:
        server = ATXPServer(wallet_address="0x...")

        @server.tool(price=5.00, description="Audit a smart contract")
        async def audit_contract(address: str, chain: str = "ethereum"):
            return await atlas.skills.auditor.scan(address, chain)

        @server.tool(price=1.00, description="Get alpha signal")
        async def get_signal(token: str):
            return await atlas.skills.alpha.generate(token)

        # Mount on FastAPI app
        server.mount(app)
    """

    def __init__(
        self,
        wallet_address: str,
        name: str = "ATLAS MCP Server",
        description: str = "Autonomous trading agent services",
        version: str = "1.0.0",
    ):
        self.wallet_address = wallet_address
        self.name = name
        self.description = description
        self.version = version

        self._tools: dict[str, dict] = {}
        self._revenue: dict[str, ToolRevenue] = {}
        self._verifier = PaymentVerifier()

    def tool(
        self,
        price: float | Decimal = 0,
        currency: str = "USD",
        description: str = "",
        tier: PricingTier = PricingTier.BASIC,
        rate_limit: int = 100,  # calls per minute
    ):
        """
        Decorator to register a paid tool.

        Example:
            @server.tool(price=5.00, description="Audit contract")
            async def audit_contract(address: str):
                ...
        """
        def decorator(func: Callable) -> Callable:
            tool_name = func.__name__

            self._tools[tool_name] = {
                "name": tool_name,
                "description": description or func.__doc__ or "",
                "handler": func,
                "pricing": {
                    "price": float(price),
                    "currency": currency,
                    "tier": tier.value,
                },
                "rate_limit": rate_limit,
                "parameters": self._extract_parameters(func),
            }

            self._revenue[tool_name] = ToolRevenue(tool_name=tool_name)

            logger.info(
                "atxp_tool_registered",
                tool=tool_name,
                price=price,
                currency=currency,
            )

            return func

        return decorator

    def _extract_parameters(self, func: Callable) -> list[dict]:
        """Extract parameter info from function signature."""
        import inspect

        params = []
        sig = inspect.signature(func)

        for name, param in sig.parameters.items():
            if name in ("self", "payment"):
                continue

            param_info = {
                "name": name,
                "required": param.default == inspect.Parameter.empty,
            }

            if param.annotation != inspect.Parameter.empty:
                param_info["type"] = param.annotation.__name__

            if param.default != inspect.Parameter.empty:
                param_info["default"] = param.default

            params.append(param_info)

        return params

    async def handle_call(
        self,
        tool_name: str,
        params: dict[str, Any],
        payment: dict | None = None,
    ) -> dict:
        """Handle a tool call with payment verification."""
        tool = self._tools.get(tool_name)

        if not tool:
            raise HTTPException(status_code=404, detail=f"Tool not found: {tool_name}")

        pricing = tool["pricing"]
        price = Decimal(str(pricing["price"]))

        # Verify payment if required
        if price > 0:
            if not payment:
                raise HTTPException(
                    status_code=402,
                    detail={
                        "error": "Payment required",
                        "price": float(price),
                        "currency": pricing["currency"],
                        "wallet": self.wallet_address,
                    },
                )

            payment_req = PaymentRequest(
                from_address=payment["from"],
                amount=Decimal(str(payment["amount"])),
                currency=payment["currency"],
                nonce=payment["nonce"],
                signature=payment["signature"],
                timestamp=payment.get("timestamp", int(time.time())),
            )

            requirement = PaymentRequirement(price, pricing["currency"])
            try:
                requirement.verify(payment_req, tool_name, self.wallet_address)
            except PaymentError as e:
                raise HTTPException(status_code=402, detail=str(e))

            # Update revenue
            revenue = self._revenue[tool_name]
            revenue.paid_calls += 1
            revenue.total_revenue += price
            revenue.unique_callers.add(payment_req.from_address)

        # Execute tool
        try:
            handler = tool["handler"]
            result = await handler(**params)

            # Update stats
            revenue = self._revenue[tool_name]
            revenue.total_calls += 1
            revenue.last_call_at = datetime.utcnow()

            return {
                "success": True,
                "result": result,
                "payment_tx": str(uuid.uuid4()) if price > 0 else None,
            }

        except Exception as e:
            logger.error("tool_execution_error", tool=tool_name, error=str(e))
            raise HTTPException(status_code=500, detail=str(e))

    def get_tools(self) -> list[dict]:
        """Get list of available tools with pricing."""
        return [
            {
                "name": tool["name"],
                "description": tool["description"],
                "pricing": tool["pricing"],
                "parameters": tool["parameters"],
            }
            for tool in self._tools.values()
        ]

    def get_revenue_stats(self) -> dict:
        """Get revenue statistics."""
        total_revenue = sum(r.total_revenue for r in self._revenue.values())
        total_calls = sum(r.total_calls for r in self._revenue.values())
        paid_calls = sum(r.paid_calls for r in self._revenue.values())

        return {
            "total_revenue_usd": str(total_revenue),
            "total_calls": total_calls,
            "paid_calls": paid_calls,
            "unique_callers": len(
                set().union(*(r.unique_callers for r in self._revenue.values()))
            ),
            "by_tool": {
                name: {
                    "calls": r.total_calls,
                    "paid_calls": r.paid_calls,
                    "revenue": str(r.total_revenue),
                    "unique_callers": len(r.unique_callers),
                }
                for name, r in self._revenue.items()
            },
            "wallet_address": self.wallet_address,
        }

    def mount(self, app: FastAPI, prefix: str = "/mcp"):
        """Mount ATXP endpoints on a FastAPI app."""

        @app.get(f"{prefix}/tools")
        async def list_tools():
            return {
                "server": {
                    "name": self.name,
                    "description": self.description,
                    "version": self.version,
                    "wallet": self.wallet_address,
                },
                "tools": self.get_tools(),
            }

        @app.post(f"{prefix}/call")
        async def call_tool(request: Request):
            data = await request.json()

            tool_name = data.get("tool")
            params = data.get("params", {})
            payment = data.get("payment")

            return await self.handle_call(tool_name, params, payment)

        @app.get(f"{prefix}/stats")
        async def get_stats():
            return self.get_revenue_stats()

        logger.info(
            "atxp_server_mounted",
            prefix=prefix,
            tools=list(self._tools.keys()),
        )


# Pre-configured ATLAS tools with pricing
class ATLASToolPricing:
    """Standard pricing for ATLAS tools."""

    AUDIT_CONTRACT = ToolPricing(
        price=Decimal("5.00"),
        tier=PricingTier.PREMIUM,
        free_calls_per_day=1,
    )

    AUDIT_QUICK_SCAN = ToolPricing(
        price=Decimal("1.00"),
        tier=PricingTier.STANDARD,
        free_calls_per_day=5,
    )

    ALPHA_SIGNAL = ToolPricing(
        price=Decimal("1.00"),
        tier=PricingTier.STANDARD,
    )

    ALPHA_WHALE_ALERT = ToolPricing(
        price=Decimal("0.25"),
        tier=PricingTier.BASIC,
        free_calls_per_day=10,
    )

    ARBITRAGE_OPPORTUNITY = ToolPricing(
        price=Decimal("0.50"),
        tier=PricingTier.BASIC,
    )

    ARBITRAGE_CROSS_CHAIN = ToolPricing(
        price=Decimal("2.00"),
        tier=PricingTier.STANDARD,
    )

    PRICE_FEED = ToolPricing(
        price=Decimal("0.01"),
        tier=PricingTier.BASIC,
        free_calls_per_day=100,
    )
