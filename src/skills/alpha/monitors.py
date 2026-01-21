"""On-chain monitors for alpha generation."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


class MoveType(Enum):
    """Type of whale movement."""

    TRANSFER = "transfer"
    SWAP = "swap"
    DEPOSIT = "deposit"
    WITHDRAW = "withdraw"
    MINT = "mint"
    BURN = "burn"
    STAKE = "stake"
    UNSTAKE = "unstake"


@dataclass
class WhaleMove:
    """A whale wallet movement."""

    tx_hash: str
    wallet_address: str
    move_type: MoveType
    token: str
    amount: Decimal
    amount_usd: Decimal
    chain: str
    from_address: str | None = None
    to_address: str | None = None
    protocol: str | None = None
    block_number: int | None = None
    timestamp: datetime = field(default_factory=datetime.utcnow)
    wallet_label: str | None = None

    @property
    def is_significant(self) -> bool:
        """Check if move is significant (>$100k)."""
        return self.amount_usd >= Decimal("100000")


@dataclass
class TokenDeployment:
    """A new token deployment."""

    address: str
    name: str
    symbol: str
    deployer: str
    chain: str
    initial_supply: Decimal | None = None
    deployed_at: datetime = field(default_factory=datetime.utcnow)
    verified: bool = False
    has_liquidity: bool = False


@dataclass
class LiquidityEvent:
    """A liquidity event (add/remove)."""

    tx_hash: str
    pool_address: str
    token0: str
    token1: str
    amount0: Decimal
    amount1: Decimal
    amount_usd: Decimal
    event_type: str  # "add" or "remove"
    chain: str
    dex: str
    timestamp: datetime = field(default_factory=datetime.utcnow)


class WhaleMonitor:
    """Monitors whale wallet activity."""

    # Known whale wallets (simplified list)
    KNOWN_WHALES = {
        "0x28C6c06298d514Db089934071355E5743bf21d60": "Binance Hot Wallet",
        "0x21a31Ee1afC51d94C2eFcCAa2092aD1028285549": "Binance Cold Wallet",
        "0x47ac0Fb4F2D84898e4D9E7b4DaB3C24507a6D503": "Binance",
        "0xDFd5293D8e347dFe59E90eFd55b2956a1343963d": "Alameda",
        "0x8103683202aa8DA10536036EDef04CDd865C225E": "Jump Trading",
        "0x6B75d8AF000000e20B7a7DDf000Ba900b4009A80": "Wintermute",
    }

    # Minimum USD value to track
    MIN_TRACK_USD = Decimal("50000")

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._http_client = httpx.AsyncClient(timeout=30)
        self._recent_moves: list[WhaleMove] = []
        self._monitoring = False
        self._callbacks: list[Any] = []

    async def close(self) -> None:
        """Close HTTP client."""
        await self._http_client.aclose()

    async def fetch_whale_transactions(
        self,
        chain: str = "ethereum",
        limit: int = 50,
    ) -> list[WhaleMove]:
        """Fetch recent whale transactions."""
        moves = []

        # In production, this would query:
        # - Etherscan API for large transfers
        # - Dune Analytics for whale tracking
        # - Custom indexer for real-time monitoring

        # Mock implementation - would be replaced with real API calls
        for address, label in list(self.KNOWN_WHALES.items())[:5]:
            try:
                txs = await self._fetch_wallet_transactions(address, chain)
                for tx in txs[:limit]:
                    move = self._parse_transaction(tx, address, label, chain)
                    if move and move.amount_usd >= self.MIN_TRACK_USD:
                        moves.append(move)
            except Exception as e:
                logger.debug("fetch_error", wallet=address, error=str(e))

        self._recent_moves = moves
        logger.info("whale_moves_fetched", count=len(moves))

        return moves

    async def _fetch_wallet_transactions(
        self,
        address: str,
        chain: str,
    ) -> list[dict]:
        """Fetch transactions for a specific wallet."""
        # This would use Etherscan API
        api_urls = {
            "ethereum": "https://api.etherscan.io/api",
            "arbitrum": "https://api.arbiscan.io/api",
            "base": "https://api.basescan.org/api",
        }

        api_url = api_urls.get(chain)
        if not api_url:
            return []

        params = {
            "module": "account",
            "action": "txlist",
            "address": address,
            "startblock": 0,
            "endblock": 99999999,
            "page": 1,
            "offset": 20,
            "sort": "desc",
            "apikey": self.settings.etherscan_api_key,
        }

        try:
            response = await self._http_client.get(api_url, params=params)
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "1":
                return data.get("result", [])
        except Exception as e:
            logger.debug("api_error", error=str(e))

        return []

    def _parse_transaction(
        self,
        tx: dict,
        wallet_address: str,
        wallet_label: str,
        chain: str,
    ) -> WhaleMove | None:
        """Parse a transaction into a WhaleMove."""
        try:
            value = Decimal(tx.get("value", "0")) / Decimal("1e18")

            # Skip small transactions
            if value < Decimal("1"):
                return None

            # Determine move type
            from_addr = tx.get("from", "").lower()
            to_addr = tx.get("to", "").lower()

            if from_addr == wallet_address.lower():
                move_type = MoveType.TRANSFER
            else:
                move_type = MoveType.TRANSFER

            # Estimate USD value (simplified - would use price feed)
            eth_price = Decimal("2000")  # Mock price
            amount_usd = value * eth_price

            return WhaleMove(
                tx_hash=tx.get("hash", ""),
                wallet_address=wallet_address,
                move_type=move_type,
                token="ETH",
                amount=value,
                amount_usd=amount_usd,
                chain=chain,
                from_address=from_addr,
                to_address=to_addr,
                block_number=int(tx.get("blockNumber", 0)),
                wallet_label=wallet_label,
            )
        except Exception:
            return None

    async def monitor_whales(
        self,
        interval_seconds: int = 30,
        chains: list[str] | None = None,
    ) -> None:
        """Continuously monitor whale activity."""
        if chains is None:
            chains = ["ethereum"]

        self._monitoring = True
        logger.info("whale_monitoring_started", chains=chains)

        while self._monitoring:
            try:
                for chain in chains:
                    moves = await self.fetch_whale_transactions(chain=chain)

                    # Notify callbacks of significant moves
                    for move in moves:
                        if move.is_significant:
                            await self._notify_callbacks(move)

                await asyncio.sleep(interval_seconds)
            except Exception as e:
                logger.error("monitor_error", error=str(e))
                await asyncio.sleep(10)

    async def stop_monitoring(self) -> None:
        """Stop whale monitoring."""
        self._monitoring = False
        logger.info("whale_monitoring_stopped")

    def register_callback(self, callback: Any) -> None:
        """Register a callback for whale moves."""
        self._callbacks.append(callback)

    async def _notify_callbacks(self, move: WhaleMove) -> None:
        """Notify callbacks of a whale move."""
        for callback in self._callbacks:
            try:
                await callback(move)
            except Exception as e:
                logger.error("callback_error", error=str(e))

    def get_recent_moves(
        self,
        limit: int = 20,
        min_usd: Decimal | None = None,
    ) -> list[WhaleMove]:
        """Get recent whale moves."""
        moves = self._recent_moves.copy()

        if min_usd:
            moves = [m for m in moves if m.amount_usd >= min_usd]

        return moves[:limit]

    def get_stats(self) -> dict[str, Any]:
        """Get monitor statistics."""
        if not self._recent_moves:
            return {
                "total_moves": 0,
                "significant_moves": 0,
                "total_volume_usd": 0,
                "monitoring": self._monitoring,
            }

        significant = [m for m in self._recent_moves if m.is_significant]
        total_volume = sum(m.amount_usd for m in self._recent_moves)

        return {
            "total_moves": len(self._recent_moves),
            "significant_moves": len(significant),
            "total_volume_usd": float(total_volume),
            "wallets_tracked": len(self.KNOWN_WHALES),
            "monitoring": self._monitoring,
        }
