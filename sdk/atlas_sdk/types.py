"""Type definitions for ATLAS SDK."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any


class Chain(Enum):
    """Supported blockchain networks."""
    ETHEREUM = "ethereum"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    BASE = "base"
    POLYGON = "polygon"
    BSC = "bsc"
    AVALANCHE = "avalanche"


@dataclass
class Token:
    """A token on a blockchain."""
    symbol: str
    address: str
    chain: Chain
    decimals: int = 18
    name: str | None = None


@dataclass
class Trade:
    """A completed trade."""
    id: str
    token: str
    chain: Chain
    side: str  # "buy" or "sell"
    amount: Decimal
    price: Decimal
    value_usd: Decimal
    gas_cost_usd: Decimal
    tx_hash: str | None = None
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Opportunity:
    """A trading opportunity."""
    id: str
    type: str  # "arbitrage", "liquidation", etc.
    token: str
    chain: Chain
    expected_profit_usd: Decimal
    confidence: float
    expires_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Position:
    """A portfolio position."""
    token: str
    chain: Chain
    amount: Decimal
    value_usd: Decimal
    entry_price: Decimal
    current_price: Decimal
    pnl_usd: Decimal
    pnl_percent: float


@dataclass
class PortfolioState:
    """Current portfolio state."""
    total_value_usd: Decimal
    positions: list[Position]
    available_usd: Decimal
    total_pnl_usd: Decimal
    total_pnl_percent: float
    updated_at: datetime = field(default_factory=datetime.utcnow)
