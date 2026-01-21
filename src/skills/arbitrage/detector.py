"""Arbitrage opportunity detector."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.skills.arbitrage.price_feed import PriceFeed, TokenPrice

logger = structlog.get_logger()


@dataclass
class ArbOpportunity:
    """An arbitrage opportunity."""

    id: str
    token_in: str
    token_out: str
    buy_dex: str
    sell_dex: str
    chain: str
    buy_price: Decimal
    sell_price: Decimal
    spread_percent: float
    estimated_profit_usd: Decimal
    estimated_gas_usd: Decimal
    net_profit_usd: Decimal
    amount_in: Decimal
    amount_out: Decimal
    liquidity_ok: bool = True
    detected_at: datetime = field(default_factory=datetime.utcnow)
    expires_at: datetime | None = None

    @property
    def is_profitable(self) -> bool:
        """Check if opportunity is profitable after gas."""
        return self.net_profit_usd > 0

    @property
    def roi_percent(self) -> float:
        """Calculate return on investment."""
        if self.amount_in == 0:
            return 0
        return float(self.net_profit_usd / self.amount_in * 100)


class ArbDetector:
    """Detects arbitrage opportunities across DEXs."""

    # Minimum spread to consider (as percentage)
    MIN_SPREAD_PERCENT = 0.3

    # Estimated gas costs per chain (in USD)
    GAS_ESTIMATES = {
        "ethereum": Decimal("50"),
        "arbitrum": Decimal("2"),
        "base": Decimal("1"),
    }

    # Default trade amount for calculations
    DEFAULT_AMOUNT_USD = Decimal("10000")

    def __init__(
        self,
        price_feed: PriceFeed,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.price_feed = price_feed
        self._opportunities: list[ArbOpportunity] = []
        self._opportunity_count = 0

    def _generate_opportunity_id(self) -> str:
        """Generate a unique opportunity ID."""
        self._opportunity_count += 1
        return f"arb_{self._opportunity_count}_{datetime.utcnow().timestamp():.0f}"

    def find_opportunities(
        self,
        min_profit_usd: Decimal | None = None,
    ) -> list[ArbOpportunity]:
        """Find all current arbitrage opportunities."""
        if min_profit_usd is None:
            min_profit_usd = Decimal(str(self.settings.agent_min_profit_usd))

        opportunities = []
        all_prices = self.price_feed.get_all_prices()

        for pair_key, dex_prices in all_prices.items():
            if len(dex_prices) < 2:
                continue  # Need at least 2 DEXs to arbitrage

            # Compare all DEX pairs
            dex_list = list(dex_prices.items())
            for i in range(len(dex_list)):
                for j in range(i + 1, len(dex_list)):
                    dex1_name, price1 = dex_list[i]
                    dex2_name, price2 = dex_list[j]

                    opp = self._check_opportunity(
                        price1=price1,
                        price2=price2,
                        dex1=dex1_name,
                        dex2=dex2_name,
                        min_profit_usd=min_profit_usd,
                    )

                    if opp and opp.is_profitable:
                        opportunities.append(opp)

        # Sort by profit
        opportunities.sort(key=lambda o: o.net_profit_usd, reverse=True)

        self._opportunities = opportunities
        logger.info("opportunities_found", count=len(opportunities))

        return opportunities

    def _check_opportunity(
        self,
        price1: TokenPrice,
        price2: TokenPrice,
        dex1: str,
        dex2: str,
        min_profit_usd: Decimal,
    ) -> ArbOpportunity | None:
        """Check if there's an arbitrage opportunity between two prices."""
        if price1.price == 0 or price2.price == 0:
            return None

        # Determine which direction is profitable
        if price1.price < price2.price:
            buy_price = price1.price
            sell_price = price2.price
            buy_dex = dex1
            sell_dex = dex2
            buy_liquidity = price1.liquidity
            sell_liquidity = price2.liquidity
        else:
            buy_price = price2.price
            sell_price = price1.price
            buy_dex = dex2
            sell_dex = dex1
            buy_liquidity = price2.liquidity
            sell_liquidity = price1.liquidity

        # Calculate spread
        spread = (sell_price - buy_price) / buy_price
        spread_percent = float(spread * 100)

        if spread_percent < self.MIN_SPREAD_PERCENT:
            return None

        # Calculate potential profit
        chain = price1.chain
        gas_cost = self.GAS_ESTIMATES.get(chain, Decimal("50"))

        # Use default amount or adjust based on liquidity
        amount_in = self.DEFAULT_AMOUNT_USD
        if buy_liquidity and sell_liquidity:
            max_amount = min(buy_liquidity, sell_liquidity) * Decimal("0.1")
            amount_in = min(amount_in, max_amount)

        # Calculate outputs
        gross_profit = amount_in * spread
        net_profit = gross_profit - gas_cost

        # Check if profitable after minimum threshold
        if net_profit < min_profit_usd:
            return None

        # Check liquidity
        liquidity_ok = True
        if buy_liquidity and buy_liquidity < amount_in * 2:
            liquidity_ok = False
        if sell_liquidity and sell_liquidity < amount_in * 2:
            liquidity_ok = False

        return ArbOpportunity(
            id=self._generate_opportunity_id(),
            token_in=price1.token_in,
            token_out=price1.token_out,
            buy_dex=buy_dex,
            sell_dex=sell_dex,
            chain=chain,
            buy_price=buy_price,
            sell_price=sell_price,
            spread_percent=spread_percent,
            estimated_profit_usd=gross_profit,
            estimated_gas_usd=gas_cost,
            net_profit_usd=net_profit,
            amount_in=amount_in,
            amount_out=amount_in * (Decimal("1") + spread),
            liquidity_ok=liquidity_ok,
        )

    async def monitor_opportunities(
        self,
        callback: Any | None = None,
        min_profit_usd: Decimal | None = None,
    ) -> None:
        """Register callback for new opportunities."""
        if callback:
            async def price_callback(update):
                opportunities = self.find_opportunities(min_profit_usd)
                for opp in opportunities:
                    if opp.is_profitable:
                        await callback(opp)

            self.price_feed.register_callback(price_callback)

    def get_best_opportunity(self) -> ArbOpportunity | None:
        """Get the most profitable current opportunity."""
        if not self._opportunities:
            return None
        return self._opportunities[0]

    def get_opportunities_by_chain(
        self,
        chain: str,
    ) -> list[ArbOpportunity]:
        """Get opportunities for a specific chain."""
        return [o for o in self._opportunities if o.chain == chain]

    def get_opportunities_by_pair(
        self,
        token_in: str,
        token_out: str,
    ) -> list[ArbOpportunity]:
        """Get opportunities for a specific pair."""
        return [
            o for o in self._opportunities
            if o.token_in == token_in and o.token_out == token_out
        ]

    def validate_opportunity(
        self,
        opportunity: ArbOpportunity,
    ) -> tuple[bool, str]:
        """Validate if an opportunity is still valid."""
        # Check if opportunity has expired
        if opportunity.expires_at and datetime.utcnow() > opportunity.expires_at:
            return False, "Opportunity expired"

        # Re-fetch current prices
        buy_price = self.price_feed.get_price(
            opportunity.token_in,
            opportunity.token_out,
            opportunity.buy_dex,
        )
        sell_price = self.price_feed.get_price(
            opportunity.token_in,
            opportunity.token_out,
            opportunity.sell_dex,
        )

        if not buy_price or not sell_price:
            return False, "Prices no longer available"

        if isinstance(buy_price, dict) or isinstance(sell_price, dict):
            return False, "Invalid price format"

        # Recalculate spread
        current_spread = (sell_price.price - buy_price.price) / buy_price.price
        original_spread = Decimal(str(opportunity.spread_percent)) / 100

        # Check if spread has decreased significantly
        if current_spread < original_spread * Decimal("0.5"):
            return False, "Spread decreased significantly"

        # Check liquidity
        if not opportunity.liquidity_ok:
            return False, "Insufficient liquidity"

        return True, "Opportunity valid"

    def get_stats(self) -> dict[str, Any]:
        """Get detector statistics."""
        if not self._opportunities:
            return {
                "total_opportunities": 0,
                "profitable_opportunities": 0,
                "best_profit_usd": 0,
                "avg_spread_percent": 0,
            }

        profitable = [o for o in self._opportunities if o.is_profitable]

        return {
            "total_opportunities": len(self._opportunities),
            "profitable_opportunities": len(profitable),
            "best_profit_usd": float(self._opportunities[0].net_profit_usd) if self._opportunities else 0,
            "avg_spread_percent": sum(o.spread_percent for o in self._opportunities) / len(self._opportunities),
            "by_chain": {
                chain: len(self.get_opportunities_by_chain(chain))
                for chain in set(o.chain for o in self._opportunities)
            },
        }
