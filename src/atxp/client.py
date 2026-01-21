"""ATXP Client - Connect to and pay for MCP tool calls.

Enables ATLAS to consume paid MCP services like:
- Premium price feeds
- Contract analysis APIs
- Whale tracking services
- MEV protection relays
"""

import asyncio
import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Awaitable
from enum import Enum

import httpx
import structlog
from eth_account import Account
from eth_account.messages import encode_defunct
from web3 import Web3

from src.config import get_settings

logger = structlog.get_logger()


class PaymentStatus(Enum):
    """Payment status."""
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    REFUNDED = "refunded"


@dataclass
class Payment:
    """A payment for an MCP tool call."""
    id: str
    tool_name: str
    server_url: str
    amount: Decimal
    currency: str
    status: PaymentStatus
    tx_hash: str | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    confirmed_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCall:
    """A call to a paid MCP tool."""
    id: str
    server_url: str
    tool_name: str
    params: dict[str, Any]
    payment: Payment | None = None
    result: Any = None
    error: str | None = None
    latency_ms: float = 0
    created_at: datetime = field(default_factory=datetime.utcnow)


class ATXPWallet:
    """
    ATXP-compatible wallet for agent payments.

    Supports:
    - Native ATXP accounts
    - Ethereum/EVM wallets
    - Payment signing and verification
    """

    def __init__(
        self,
        private_key: str | None = None,
        atxp_account_id: str | None = None,
    ):
        self.settings = get_settings()

        if private_key:
            self.account = Account.from_key(private_key)
            self.address = self.account.address
            self.wallet_type = "evm"
        elif atxp_account_id:
            self.atxp_account_id = atxp_account_id
            self.address = atxp_account_id
            self.wallet_type = "atxp"
            self.account = None
        else:
            # Use agent's existing wallet
            if self.settings.wallet_private_key:
                self.account = Account.from_key(self.settings.wallet_private_key)
                self.address = self.account.address
                self.wallet_type = "evm"
            else:
                raise ValueError("No wallet configured")

        self.balance_cache: dict[str, Decimal] = {}
        self._http_client = httpx.AsyncClient(timeout=10)

        logger.info(
            "atxp_wallet_initialized",
            address=self.address,
            type=self.wallet_type,
        )

    def sign_payment(
        self,
        server_url: str,
        tool_name: str,
        amount: Decimal,
        currency: str,
        nonce: str,
    ) -> str:
        """Sign a payment authorization."""
        # Create payment message
        message = json.dumps({
            "type": "atxp_payment",
            "version": "1.0",
            "from": self.address,
            "to": server_url,
            "tool": tool_name,
            "amount": str(amount),
            "currency": currency,
            "nonce": nonce,
            "timestamp": int(time.time()),
        }, sort_keys=True)

        if self.wallet_type == "evm":
            # Sign with Ethereum wallet
            message_hash = encode_defunct(text=message)
            signed = self.account.sign_message(message_hash)
            return f"0x{signed.signature.hex()}"
        else:
            # ATXP native signing would go here
            return hashlib.sha256(message.encode()).hexdigest()

    async def get_balance(self, currency: str = "USD") -> Decimal:
        """Get wallet balance for a currency."""
        if currency in self.balance_cache:
            return self.balance_cache[currency]

        # In production, query ATXP API or chain
        # For now, return mock balance
        return Decimal("1000.00")

    async def has_sufficient_balance(self, amount: Decimal, currency: str = "USD") -> bool:
        """Check if wallet has sufficient balance."""
        balance = await self.get_balance(currency)
        return balance >= amount


class MCPServerConnection:
    """Connection to a paid MCP server."""

    def __init__(
        self,
        url: str,
        wallet: ATXPWallet,
        auto_pay: bool = True,
        max_price_per_call: Decimal = Decimal("10.00"),
    ):
        self.url = url.rstrip("/")
        self.wallet = wallet
        self.auto_pay = auto_pay
        self.max_price_per_call = max_price_per_call

        self._http_client = httpx.AsyncClient(timeout=30)
        self._tools: dict[str, dict] = {}
        self._call_history: list[ToolCall] = []

    async def connect(self) -> dict:
        """Connect to the MCP server and discover tools."""
        try:
            response = await self._http_client.get(f"{self.url}/mcp/tools")
            response.raise_for_status()

            data = response.json()
            self._tools = {tool["name"]: tool for tool in data.get("tools", [])}

            logger.info(
                "mcp_server_connected",
                url=self.url,
                tools=list(self._tools.keys()),
            )

            return {
                "connected": True,
                "tools": list(self._tools.keys()),
                "server_info": data.get("server_info", {}),
            }

        except Exception as e:
            logger.error("mcp_connection_failed", url=self.url, error=str(e))
            return {"connected": False, "error": str(e)}

    async def call(
        self,
        tool_name: str,
        params: dict[str, Any] | None = None,
        max_price: Decimal | None = None,
    ) -> Any:
        """Call a tool on the MCP server, paying if required."""
        call_id = str(uuid.uuid4())
        start_time = time.time()

        tool_call = ToolCall(
            id=call_id,
            server_url=self.url,
            tool_name=tool_name,
            params=params or {},
        )

        try:
            # Get tool info and pricing
            tool_info = self._tools.get(tool_name)
            if not tool_info:
                # Refresh tools list
                await self.connect()
                tool_info = self._tools.get(tool_name)

            if not tool_info:
                raise ValueError(f"Tool not found: {tool_name}")

            # Check if payment required
            pricing = tool_info.get("pricing", {})
            price = Decimal(str(pricing.get("price", 0)))
            currency = pricing.get("currency", "USD")

            if price > 0:
                # Check price limit
                effective_max = max_price or self.max_price_per_call
                if price > effective_max:
                    raise ValueError(
                        f"Tool price ${price} exceeds max ${effective_max}"
                    )

                # Check balance
                if not await self.wallet.has_sufficient_balance(price, currency):
                    raise ValueError("Insufficient balance for tool call")

                # Create and sign payment
                nonce = str(uuid.uuid4())
                signature = self.wallet.sign_payment(
                    server_url=self.url,
                    tool_name=tool_name,
                    amount=price,
                    currency=currency,
                    nonce=nonce,
                )

                tool_call.payment = Payment(
                    id=nonce,
                    tool_name=tool_name,
                    server_url=self.url,
                    amount=price,
                    currency=currency,
                    status=PaymentStatus.PENDING,
                )

                # Make paid call
                response = await self._http_client.post(
                    f"{self.url}/mcp/call",
                    json={
                        "tool": tool_name,
                        "params": params or {},
                        "payment": {
                            "from": self.wallet.address,
                            "amount": str(price),
                            "currency": currency,
                            "nonce": nonce,
                            "signature": signature,
                        },
                    },
                )

            else:
                # Free call
                response = await self._http_client.post(
                    f"{self.url}/mcp/call",
                    json={
                        "tool": tool_name,
                        "params": params or {},
                    },
                )

            response.raise_for_status()
            result = response.json()

            # Update payment status
            if tool_call.payment:
                tool_call.payment.status = PaymentStatus.CONFIRMED
                tool_call.payment.confirmed_at = datetime.utcnow()
                tool_call.payment.tx_hash = result.get("payment_tx")

            tool_call.result = result.get("result")
            tool_call.latency_ms = (time.time() - start_time) * 1000

            logger.info(
                "mcp_tool_called",
                tool=tool_name,
                price=str(price) if price > 0 else "free",
                latency_ms=tool_call.latency_ms,
            )

            return tool_call.result

        except Exception as e:
            tool_call.error = str(e)
            if tool_call.payment:
                tool_call.payment.status = PaymentStatus.FAILED

            logger.error(
                "mcp_tool_call_failed",
                tool=tool_name,
                error=str(e),
            )
            raise

        finally:
            self._call_history.append(tool_call)

    def get_call_history(self, limit: int = 100) -> list[ToolCall]:
        """Get recent call history."""
        return self._call_history[-limit:]

    def get_total_spent(self) -> Decimal:
        """Get total amount spent on tool calls."""
        return sum(
            call.payment.amount
            for call in self._call_history
            if call.payment and call.payment.status == PaymentStatus.CONFIRMED
        )


class ATXPClient:
    """
    ATXP Client for consuming paid MCP services.

    Example:
        client = ATXPClient(wallet=my_wallet)

        # Connect to premium price feed
        prices = await client.connect("mcp://premium-prices.example")

        # Call and pay automatically
        eth_price = await prices.call("get_price", {"token": "ETH"})
    """

    def __init__(
        self,
        wallet: ATXPWallet | None = None,
        auto_pay: bool = True,
        max_price_per_call: Decimal = Decimal("10.00"),
        spending_limit_daily: Decimal = Decimal("100.00"),
    ):
        self.wallet = wallet or ATXPWallet()
        self.auto_pay = auto_pay
        self.max_price_per_call = max_price_per_call
        self.spending_limit_daily = spending_limit_daily

        self._connections: dict[str, MCPServerConnection] = {}
        self._daily_spent = Decimal("0")
        self._daily_reset_at = datetime.utcnow()

    async def connect(self, server_url: str) -> MCPServerConnection:
        """Connect to an MCP server."""
        if server_url in self._connections:
            return self._connections[server_url]

        connection = MCPServerConnection(
            url=server_url,
            wallet=self.wallet,
            auto_pay=self.auto_pay,
            max_price_per_call=self.max_price_per_call,
        )

        await connection.connect()
        self._connections[server_url] = connection

        return connection

    async def call(
        self,
        server_url: str,
        tool_name: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Shorthand to connect and call a tool."""
        connection = await self.connect(server_url)
        return await connection.call(tool_name, params)

    def get_spending_summary(self) -> dict:
        """Get spending summary across all connections."""
        total_calls = sum(
            len(conn._call_history) for conn in self._connections.values()
        )
        total_spent = sum(
            conn.get_total_spent() for conn in self._connections.values()
        )

        return {
            "servers_connected": len(self._connections),
            "total_calls": total_calls,
            "total_spent_usd": str(total_spent),
            "daily_limit_usd": str(self.spending_limit_daily),
            "wallet_address": self.wallet.address,
        }


# Pre-configured connections for common services
class PremiumServices:
    """Pre-configured connections to premium MCP services."""

    PRICE_FEEDS = {
        "coingecko_pro": "mcp://api.coingecko.com/pro",
        "chainlink": "mcp://oracle.chain.link",
        "pyth": "mcp://pyth.network",
    }

    ANALYTICS = {
        "dune": "mcp://api.dune.com",
        "nansen": "mcp://api.nansen.ai",
        "arkham": "mcp://api.arkhamintelligence.com",
    }

    SECURITY = {
        "forta": "mcp://api.forta.network",
        "certik": "mcp://api.certik.com",
        "chainalysis": "mcp://api.chainalysis.com",
    }

    MEV_PROTECTION = {
        "flashbots": "mcp://rpc.flashbots.net",
        "bloxroute": "mcp://api.bloxroute.com",
        "eden": "mcp://api.edennetwork.io",
    }
