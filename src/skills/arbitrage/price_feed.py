"""Price feed for monitoring DEX prices."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


@dataclass
class TokenPrice:
    """Price data for a token pair."""

    token_in: str
    token_out: str
    price: Decimal
    dex: str
    chain: str
    liquidity: Decimal | None = None
    volume_24h: Decimal | None = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class PriceUpdate:
    """A price update event."""

    pair: str
    dex: str
    chain: str
    old_price: Decimal | None
    new_price: Decimal
    change_percent: float
    timestamp: datetime = field(default_factory=datetime.utcnow)


class PriceFeed:
    """Monitors prices across multiple DEXs."""

    # DEX subgraph endpoints
    SUBGRAPHS = {
        "ethereum": {
            "uniswap_v3": "https://api.thegraph.com/subgraphs/name/uniswap/uniswap-v3",
            "uniswap_v2": "https://api.thegraph.com/subgraphs/name/uniswap/uniswap-v2",
            "sushiswap": "https://api.thegraph.com/subgraphs/name/sushiswap/exchange",
        },
        "arbitrum": {
            "uniswap_v3": "https://api.thegraph.com/subgraphs/name/ianlapham/uniswap-arbitrum-one",
            "sushiswap": "https://api.thegraph.com/subgraphs/name/sushiswap/exchange-arbitrum-backup",
        },
        "base": {
            "uniswap_v3": "https://api.thegraph.com/subgraphs/name/lynnshaoyu/uniswap-v3-base",
        },
    }

    # Common trading pairs
    PAIRS = [
        ("WETH", "USDC"),
        ("WETH", "USDT"),
        ("WETH", "DAI"),
        ("WBTC", "WETH"),
        ("LINK", "WETH"),
        ("UNI", "WETH"),
    ]

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._http_client = httpx.AsyncClient(timeout=30)
        self._prices: dict[str, dict[str, TokenPrice]] = {}  # pair -> dex -> price
        self._running = False
        self._callbacks: list[Any] = []

    async def close(self) -> None:
        """Close HTTP client."""
        await self._http_client.aclose()

    def _make_pair_key(self, token_in: str, token_out: str) -> str:
        """Create a consistent pair key."""
        return f"{token_in}/{token_out}"

    async def fetch_price_from_subgraph(
        self,
        dex: str,
        chain: str,
        token_in: str,
        token_out: str,
    ) -> TokenPrice | None:
        """Fetch price from a DEX subgraph."""
        subgraph_url = self.SUBGRAPHS.get(chain, {}).get(dex)
        if not subgraph_url:
            return None

        # GraphQL query for pool data
        query = """
        query GetPool($token0: String!, $token1: String!) {
            pools(
                where: {
                    token0_: { symbol_contains_nocase: $token0 }
                    token1_: { symbol_contains_nocase: $token1 }
                }
                first: 1
                orderBy: totalValueLockedUSD
                orderDirection: desc
            ) {
                id
                token0Price
                token1Price
                totalValueLockedUSD
                volumeUSD
            }
        }
        """

        try:
            response = await self._http_client.post(
                subgraph_url,
                json={
                    "query": query,
                    "variables": {"token0": token_in, "token1": token_out},
                },
            )
            response.raise_for_status()
            data = response.json()

            pools = data.get("data", {}).get("pools", [])
            if pools:
                pool = pools[0]
                price = Decimal(pool.get("token0Price", "0"))
                liquidity = Decimal(pool.get("totalValueLockedUSD", "0"))
                volume = Decimal(pool.get("volumeUSD", "0"))

                return TokenPrice(
                    token_in=token_in,
                    token_out=token_out,
                    price=price,
                    dex=dex,
                    chain=chain,
                    liquidity=liquidity,
                    volume_24h=volume,
                )

        except Exception as e:
            logger.debug("subgraph_error", dex=dex, chain=chain, error=str(e))

        return None

    async def fetch_price_from_api(
        self,
        token_in: str,
        token_out: str,
        chain: str = "ethereum",
    ) -> dict[str, TokenPrice]:
        """Fetch prices from aggregator API (1inch, 0x, etc.)."""
        # Using CoinGecko as a simple price source
        # In production, you'd use 1inch or 0x API for DEX-specific prices
        prices = {}

        try:
            # Simplified: fetch from coingecko
            url = f"https://api.coingecko.com/api/v3/simple/price"
            params = {
                "ids": f"{token_in.lower()},{token_out.lower()}",
                "vs_currencies": "usd",
            }

            response = await self._http_client.get(url, params=params)
            if response.status_code == 200:
                data = response.json()
                # This is simplified - real implementation would query each DEX
                for dex in self.SUBGRAPHS.get(chain, {}).keys():
                    prices[dex] = TokenPrice(
                        token_in=token_in,
                        token_out=token_out,
                        price=Decimal("1"),  # Placeholder
                        dex=dex,
                        chain=chain,
                    )

        except Exception as e:
            logger.debug("api_error", error=str(e))

        return prices

    async def update_prices(
        self,
        chains: list[str] | None = None,
        pairs: list[tuple[str, str]] | None = None,
    ) -> dict[str, dict[str, TokenPrice]]:
        """Update prices for all pairs across all DEXs."""
        if chains is None:
            chains = ["ethereum"]
        if pairs is None:
            pairs = self.PAIRS

        updated_prices: dict[str, dict[str, TokenPrice]] = {}

        for chain in chains:
            dexs = self.SUBGRAPHS.get(chain, {})

            for token_in, token_out in pairs:
                pair_key = self._make_pair_key(token_in, token_out)
                updated_prices[pair_key] = {}

                for dex in dexs:
                    price = await self.fetch_price_from_subgraph(
                        dex=dex,
                        chain=chain,
                        token_in=token_in,
                        token_out=token_out,
                    )

                    if price:
                        # Check for price change
                        old_price = self._prices.get(pair_key, {}).get(dex)
                        if old_price and old_price.price != price.price:
                            change = float(
                                (price.price - old_price.price) / old_price.price * 100
                            )
                            update = PriceUpdate(
                                pair=pair_key,
                                dex=dex,
                                chain=chain,
                                old_price=old_price.price,
                                new_price=price.price,
                                change_percent=change,
                            )
                            await self._notify_callbacks(update)

                        updated_prices[pair_key][dex] = price

        self._prices = updated_prices
        logger.debug("prices_updated", pairs=len(updated_prices))

        return updated_prices

    async def _notify_callbacks(self, update: PriceUpdate) -> None:
        """Notify all registered callbacks of price update."""
        for callback in self._callbacks:
            try:
                await callback(update)
            except Exception as e:
                logger.error("callback_error", error=str(e))

    def register_callback(self, callback: Any) -> None:
        """Register a callback for price updates."""
        self._callbacks.append(callback)

    async def monitor_prices(
        self,
        interval_seconds: int = 10,
        chains: list[str] | None = None,
    ) -> None:
        """Continuously monitor prices."""
        self._running = True
        logger.info("price_monitoring_started", interval=interval_seconds)

        while self._running:
            try:
                await self.update_prices(chains=chains)
                await asyncio.sleep(interval_seconds)
            except Exception as e:
                logger.error("monitor_error", error=str(e))
                await asyncio.sleep(5)

    async def stop_monitoring(self) -> None:
        """Stop price monitoring."""
        self._running = False
        logger.info("price_monitoring_stopped")

    def get_price(
        self,
        token_in: str,
        token_out: str,
        dex: str | None = None,
    ) -> TokenPrice | dict[str, TokenPrice] | None:
        """Get current price for a pair."""
        pair_key = self._make_pair_key(token_in, token_out)
        pair_prices = self._prices.get(pair_key)

        if not pair_prices:
            return None

        if dex:
            return pair_prices.get(dex)

        return pair_prices

    def get_all_prices(self) -> dict[str, dict[str, TokenPrice]]:
        """Get all current prices."""
        return self._prices.copy()

    def get_best_price(
        self,
        token_in: str,
        token_out: str,
        side: str = "buy",
    ) -> TokenPrice | None:
        """Get the best price across all DEXs."""
        pair_key = self._make_pair_key(token_in, token_out)
        pair_prices = self._prices.get(pair_key)

        if not pair_prices:
            return None

        prices = list(pair_prices.values())
        if not prices:
            return None

        if side == "buy":
            # For buying, we want the lowest price
            return min(prices, key=lambda p: p.price)
        else:
            # For selling, we want the highest price
            return max(prices, key=lambda p: p.price)

    def get_stats(self) -> dict[str, Any]:
        """Get price feed statistics."""
        return {
            "pairs_tracked": len(self._prices),
            "total_prices": sum(len(p) for p in self._prices.values()),
            "is_running": self._running,
            "callbacks_registered": len(self._callbacks),
        }
