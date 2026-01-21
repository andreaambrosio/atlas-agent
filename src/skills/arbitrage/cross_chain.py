"""Cross-Chain Bridge Arbitrage Detection.

Monitors:
- Bridge liquidity imbalances
- Cross-chain price discrepancies
- Withdrawal/deposit spreads
- Bridge fee arbitrage
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any

import httpx
import structlog

from src.config import get_settings

logger = structlog.get_logger()


class Bridge(Enum):
    """Supported bridges."""
    STARGATE = "stargate"
    HOP = "hop"
    ACROSS = "across"
    CELER = "celer"
    MULTICHAIN = "multichain"
    SYNAPSE = "synapse"
    ARBITRUM_NATIVE = "arbitrum_native"
    OPTIMISM_NATIVE = "optimism_native"
    BASE_NATIVE = "base_native"


class Chain(Enum):
    """Supported chains."""
    ETHEREUM = "ethereum"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    BASE = "base"
    POLYGON = "polygon"
    AVALANCHE = "avalanche"
    BSC = "bsc"


@dataclass
class BridgeRoute:
    """A bridge route between chains."""
    bridge: Bridge
    source_chain: Chain
    dest_chain: Chain
    token: str
    fee_bps: int
    estimated_time_minutes: int
    min_amount: Decimal
    max_amount: Decimal
    liquidity: Decimal


@dataclass
class CrossChainOpportunity:
    """A cross-chain arbitrage opportunity."""
    id: str
    token: str
    source_chain: Chain
    dest_chain: Chain
    bridge: Bridge

    # Prices
    source_price: Decimal
    dest_price: Decimal
    spread_bps: Decimal

    # Costs
    bridge_fee: Decimal
    gas_cost_source: Decimal
    gas_cost_dest: Decimal
    total_cost: Decimal

    # Profit
    gross_profit: Decimal
    net_profit: Decimal
    roi_bps: Decimal

    # Execution details
    recommended_amount: Decimal
    max_amount: Decimal
    estimated_time_minutes: int
    confidence: float

    # Timestamps
    detected_at: datetime = field(default_factory=datetime.utcnow)
    expires_at: datetime | None = None

    def is_profitable(self, min_profit_usd: Decimal = Decimal("10")) -> bool:
        return self.net_profit >= min_profit_usd

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "token": self.token,
            "source_chain": self.source_chain.value,
            "dest_chain": self.dest_chain.value,
            "bridge": self.bridge.value,
            "source_price": str(self.source_price),
            "dest_price": str(self.dest_price),
            "spread_bps": str(self.spread_bps),
            "net_profit": str(self.net_profit),
            "roi_bps": str(self.roi_bps),
            "confidence": self.confidence,
            "detected_at": self.detected_at.isoformat(),
        }


# Token addresses on different chains
TOKEN_ADDRESSES = {
    "ETH": {
        Chain.ETHEREUM: "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",  # WETH
        Chain.ARBITRUM: "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
        Chain.OPTIMISM: "0x4200000000000000000000000000000000000006",
        Chain.BASE: "0x4200000000000000000000000000000000000006",
    },
    "USDC": {
        Chain.ETHEREUM: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        Chain.ARBITRUM: "0xaf88d065e77c8cC2239327C5EDb3A432268e5831",
        Chain.OPTIMISM: "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85",
        Chain.BASE: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
    },
    "USDT": {
        Chain.ETHEREUM: "0xdAC17F958D2ee523a2206206994597C13D831ec7",
        Chain.ARBITRUM: "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9",
        Chain.OPTIMISM: "0x94b008aA00579c1307B0EF2c499aD98a8ce58e58",
    },
}

# Bridge contract addresses and APIs
BRIDGE_CONFIG = {
    Bridge.STARGATE: {
        "api": "https://api.stargate.finance/v1",
        "router": {
            Chain.ETHEREUM: "0x8731d54E9D02c286767d56ac03e8037C07e01e98",
            Chain.ARBITRUM: "0x53Bf833A5d6c4ddA888F69c22C88C9f356a41614",
        },
    },
    Bridge.HOP: {
        "api": "https://api.hop.exchange/v1",
        "bonder": {
            Chain.ETHEREUM: "0x3666f603Cc164936C1b87e207F36BEBa4AC5f18a",
        },
    },
    Bridge.ACROSS: {
        "api": "https://across.to/api",
        "spoke_pool": {
            Chain.ETHEREUM: "0x5c7BCd6E7De5423a257D81B442095A1a6ced35C5",
            Chain.ARBITRUM: "0xe35e9842fceaCA96570B734083f4a58e8F7C5f2A",
        },
    },
}


class CrossChainPriceFeed:
    """Fetches prices across multiple chains."""

    def __init__(self):
        self.settings = get_settings()
        self._http_client = httpx.AsyncClient(timeout=10)
        self._price_cache: dict[str, tuple[Decimal, datetime]] = {}
        self._cache_ttl = timedelta(seconds=5)

    async def get_price(self, token: str, chain: Chain) -> Decimal:
        """Get token price on a specific chain."""
        cache_key = f"{token}:{chain.value}"

        # Check cache
        if cache_key in self._price_cache:
            price, cached_at = self._price_cache[cache_key]
            if datetime.utcnow() - cached_at < self._cache_ttl:
                return price

        # Fetch fresh price
        price = await self._fetch_price(token, chain)
        self._price_cache[cache_key] = (price, datetime.utcnow())

        return price

    async def _fetch_price(self, token: str, chain: Chain) -> Decimal:
        """Fetch price from DEX aggregator or oracle."""
        # In production, this would call 1inch, Paraswap, or on-chain oracles
        # For now, using CoinGecko as fallback

        chain_ids = {
            Chain.ETHEREUM: "ethereum",
            Chain.ARBITRUM: "arbitrum-one",
            Chain.OPTIMISM: "optimistic-ethereum",
            Chain.BASE: "base",
            Chain.POLYGON: "polygon-pos",
        }

        try:
            token_address = TOKEN_ADDRESSES.get(token, {}).get(chain)
            if not token_address:
                return Decimal("0")

            url = f"https://api.coingecko.com/api/v3/simple/token_price/{chain_ids.get(chain, 'ethereum')}"
            params = {
                "contract_addresses": token_address,
                "vs_currencies": "usd",
            }

            response = await self._http_client.get(url, params=params)
            data = response.json()

            if token_address.lower() in data:
                return Decimal(str(data[token_address.lower()]["usd"]))

        except Exception as e:
            logger.warning("price_fetch_error", token=token, chain=chain.value, error=str(e))

        # Fallback to approximate price
        fallback_prices = {
            "ETH": Decimal("3000"),
            "USDC": Decimal("1"),
            "USDT": Decimal("1"),
        }
        return fallback_prices.get(token, Decimal("0"))

    async def get_all_prices(self, token: str, chains: list[Chain]) -> dict[Chain, Decimal]:
        """Get prices across multiple chains in parallel."""
        tasks = [self.get_price(token, chain) for chain in chains]
        prices = await asyncio.gather(*tasks)
        return dict(zip(chains, prices))


class BridgeQuoter:
    """Gets quotes from various bridges."""

    def __init__(self):
        self._http_client = httpx.AsyncClient(timeout=15)

    async def get_quote(
        self,
        bridge: Bridge,
        token: str,
        amount: Decimal,
        source_chain: Chain,
        dest_chain: Chain,
    ) -> dict:
        """Get bridge quote including fees and time."""
        if bridge == Bridge.STARGATE:
            return await self._quote_stargate(token, amount, source_chain, dest_chain)
        elif bridge == Bridge.HOP:
            return await self._quote_hop(token, amount, source_chain, dest_chain)
        elif bridge == Bridge.ACROSS:
            return await self._quote_across(token, amount, source_chain, dest_chain)
        else:
            return await self._estimate_quote(bridge, token, amount, source_chain, dest_chain)

    async def _quote_stargate(
        self,
        token: str,
        amount: Decimal,
        source_chain: Chain,
        dest_chain: Chain,
    ) -> dict:
        """Get Stargate bridge quote."""
        try:
            config = BRIDGE_CONFIG[Bridge.STARGATE]

            # Stargate chain IDs
            chain_ids = {
                Chain.ETHEREUM: 101,
                Chain.ARBITRUM: 110,
                Chain.OPTIMISM: 111,
                Chain.BASE: 184,
            }

            response = await self._http_client.get(
                f"{config['api']}/quote",
                params={
                    "srcChain": chain_ids.get(source_chain, 101),
                    "dstChain": chain_ids.get(dest_chain, 110),
                    "srcToken": token,
                    "amount": str(int(amount * 10**6)),  # USDC decimals
                },
            )

            data = response.json()

            return {
                "bridge": Bridge.STARGATE.value,
                "fee_usd": Decimal(str(data.get("fee", "0"))) / 10**6,
                "output_amount": Decimal(str(data.get("amountOut", str(amount)))) / 10**6,
                "estimated_time_minutes": 15,
                "liquidity": Decimal(str(data.get("liquidity", "1000000"))),
            }

        except Exception as e:
            logger.warning("stargate_quote_error", error=str(e))
            return await self._estimate_quote(Bridge.STARGATE, token, amount, source_chain, dest_chain)

    async def _quote_hop(
        self,
        token: str,
        amount: Decimal,
        source_chain: Chain,
        dest_chain: Chain,
    ) -> dict:
        """Get Hop Protocol quote."""
        try:
            response = await self._http_client.get(
                "https://api.hop.exchange/v1/quote",
                params={
                    "token": token,
                    "fromChain": source_chain.value,
                    "toChain": dest_chain.value,
                    "amount": str(int(amount * 10**6)),
                },
            )

            data = response.json()

            return {
                "bridge": Bridge.HOP.value,
                "fee_usd": Decimal(str(data.get("totalFee", "0"))) / 10**6,
                "output_amount": Decimal(str(data.get("estimatedReceived", str(amount)))) / 10**6,
                "estimated_time_minutes": data.get("estimatedTime", 10),
                "liquidity": Decimal("1000000"),
            }

        except Exception as e:
            logger.warning("hop_quote_error", error=str(e))
            return await self._estimate_quote(Bridge.HOP, token, amount, source_chain, dest_chain)

    async def _quote_across(
        self,
        token: str,
        amount: Decimal,
        source_chain: Chain,
        dest_chain: Chain,
    ) -> dict:
        """Get Across Protocol quote."""
        try:
            chain_ids = {
                Chain.ETHEREUM: 1,
                Chain.ARBITRUM: 42161,
                Chain.OPTIMISM: 10,
                Chain.BASE: 8453,
            }

            response = await self._http_client.get(
                "https://across.to/api/suggested-fees",
                params={
                    "token": TOKEN_ADDRESSES.get(token, {}).get(source_chain, ""),
                    "originChainId": chain_ids.get(source_chain, 1),
                    "destinationChainId": chain_ids.get(dest_chain, 42161),
                    "amount": str(int(amount * 10**6)),
                },
            )

            data = response.json()

            return {
                "bridge": Bridge.ACROSS.value,
                "fee_usd": Decimal(str(data.get("totalRelayFee", {}).get("usd", "0"))),
                "output_amount": amount - Decimal(str(data.get("totalRelayFee", {}).get("usd", "0"))),
                "estimated_time_minutes": 2,  # Across is very fast
                "liquidity": Decimal(str(data.get("liquidityAvailable", "1000000"))),
            }

        except Exception as e:
            logger.warning("across_quote_error", error=str(e))
            return await self._estimate_quote(Bridge.ACROSS, token, amount, source_chain, dest_chain)

    async def _estimate_quote(
        self,
        bridge: Bridge,
        token: str,
        amount: Decimal,
        source_chain: Chain,
        dest_chain: Chain,
    ) -> dict:
        """Estimate bridge quote when API is unavailable."""
        # Rough estimates based on typical bridge fees
        fee_rates = {
            Bridge.STARGATE: Decimal("0.001"),  # 0.1%
            Bridge.HOP: Decimal("0.002"),       # 0.2%
            Bridge.ACROSS: Decimal("0.0005"),   # 0.05%
            Bridge.CELER: Decimal("0.001"),     # 0.1%
            Bridge.SYNAPSE: Decimal("0.0015"),  # 0.15%
        }

        times = {
            Bridge.STARGATE: 15,
            Bridge.HOP: 10,
            Bridge.ACROSS: 2,
            Bridge.CELER: 20,
            Bridge.SYNAPSE: 10,
        }

        fee_rate = fee_rates.get(bridge, Decimal("0.002"))
        fee_usd = amount * fee_rate

        return {
            "bridge": bridge.value,
            "fee_usd": fee_usd,
            "output_amount": amount - fee_usd,
            "estimated_time_minutes": times.get(bridge, 15),
            "liquidity": Decimal("1000000"),
            "estimated": True,
        }


class CrossChainArbitrageDetector:
    """Detects cross-chain arbitrage opportunities."""

    def __init__(self):
        self.price_feed = CrossChainPriceFeed()
        self.bridge_quoter = BridgeQuoter()
        self.settings = get_settings()

        # Configuration
        self.min_spread_bps = 20  # 0.2% minimum spread
        self.min_profit_usd = Decimal("10")
        self.default_trade_size = Decimal("10000")  # $10k

        # Monitoring
        self.opportunities_found = 0
        self.last_scan_at: datetime | None = None

    async def scan_opportunities(
        self,
        tokens: list[str] | None = None,
        chains: list[Chain] | None = None,
    ) -> list[CrossChainOpportunity]:
        """Scan for cross-chain arbitrage opportunities."""
        tokens = tokens or ["ETH", "USDC", "USDT"]
        chains = chains or [Chain.ETHEREUM, Chain.ARBITRUM, Chain.OPTIMISM, Chain.BASE]
        bridges = [Bridge.STARGATE, Bridge.HOP, Bridge.ACROSS]

        opportunities = []
        self.last_scan_at = datetime.utcnow()

        for token in tokens:
            # Get prices across all chains
            prices = await self.price_feed.get_all_prices(token, chains)

            # Find chain pairs with price discrepancies
            for source_chain in chains:
                for dest_chain in chains:
                    if source_chain == dest_chain:
                        continue

                    source_price = prices.get(source_chain, Decimal("0"))
                    dest_price = prices.get(dest_chain, Decimal("0"))

                    if source_price == 0 or dest_price == 0:
                        continue

                    # Calculate spread
                    if dest_price > source_price:
                        spread_bps = (dest_price - source_price) / source_price * 10000
                    else:
                        continue  # Only look for buy low, sell high

                    if spread_bps < self.min_spread_bps:
                        continue

                    # Get bridge quotes
                    for bridge in bridges:
                        opp = await self._evaluate_opportunity(
                            token=token,
                            source_chain=source_chain,
                            dest_chain=dest_chain,
                            source_price=source_price,
                            dest_price=dest_price,
                            spread_bps=Decimal(str(spread_bps)),
                            bridge=bridge,
                        )

                        if opp and opp.is_profitable(self.min_profit_usd):
                            opportunities.append(opp)
                            self.opportunities_found += 1

        # Sort by profit
        opportunities.sort(key=lambda x: x.net_profit, reverse=True)

        logger.info(
            "cross_chain_scan_complete",
            tokens_scanned=len(tokens),
            chains_scanned=len(chains),
            opportunities_found=len(opportunities),
        )

        return opportunities

    async def _evaluate_opportunity(
        self,
        token: str,
        source_chain: Chain,
        dest_chain: Chain,
        source_price: Decimal,
        dest_price: Decimal,
        spread_bps: Decimal,
        bridge: Bridge,
    ) -> CrossChainOpportunity | None:
        """Evaluate a potential cross-chain opportunity."""
        try:
            amount = self.default_trade_size

            # Get bridge quote
            quote = await self.bridge_quoter.get_quote(
                bridge=bridge,
                token=token,
                amount=amount,
                source_chain=source_chain,
                dest_chain=dest_chain,
            )

            # Estimate gas costs
            gas_costs = {
                Chain.ETHEREUM: Decimal("30"),
                Chain.ARBITRUM: Decimal("1"),
                Chain.OPTIMISM: Decimal("1"),
                Chain.BASE: Decimal("0.5"),
            }

            gas_source = gas_costs.get(source_chain, Decimal("10"))
            gas_dest = gas_costs.get(dest_chain, Decimal("1"))

            # Calculate profit
            bridge_fee = quote["fee_usd"]
            total_cost = bridge_fee + gas_source + gas_dest

            gross_profit = amount * (dest_price - source_price) / source_price
            net_profit = gross_profit - total_cost

            roi_bps = net_profit / amount * 10000

            import uuid
            return CrossChainOpportunity(
                id=str(uuid.uuid4()),
                token=token,
                source_chain=source_chain,
                dest_chain=dest_chain,
                bridge=bridge,
                source_price=source_price,
                dest_price=dest_price,
                spread_bps=spread_bps,
                bridge_fee=bridge_fee,
                gas_cost_source=gas_source,
                gas_cost_dest=gas_dest,
                total_cost=total_cost,
                gross_profit=gross_profit,
                net_profit=net_profit,
                roi_bps=roi_bps,
                recommended_amount=amount,
                max_amount=quote.get("liquidity", amount),
                estimated_time_minutes=quote["estimated_time_minutes"],
                confidence=0.8 if not quote.get("estimated") else 0.5,
                expires_at=datetime.utcnow() + timedelta(minutes=5),
            )

        except Exception as e:
            logger.warning(
                "opportunity_evaluation_error",
                token=token,
                bridge=bridge.value,
                error=str(e),
            )
            return None

    def get_stats(self) -> dict:
        """Get detector statistics."""
        return {
            "opportunities_found": self.opportunities_found,
            "last_scan_at": self.last_scan_at.isoformat() if self.last_scan_at else None,
            "min_spread_bps": self.min_spread_bps,
            "min_profit_usd": str(self.min_profit_usd),
        }
