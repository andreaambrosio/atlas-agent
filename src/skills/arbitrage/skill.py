"""Arbitrage skill for ATLAS agent."""

import asyncio
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.llm import LLMInterface
from src.core.wallet import WalletManager
from src.skills.arbitrage.detector import ArbDetector, ArbOpportunity
from src.skills.arbitrage.executor import ArbExecutor
from src.skills.arbitrage.price_feed import PriceFeed
from src.skills.base import BaseSkill

logger = structlog.get_logger()


class ArbitrageSkill(BaseSkill):
    """DEX arbitrage skill."""

    name = "arbitrage"
    description = "Monitors DEX prices and executes profitable arbitrage trades"

    def __init__(
        self,
        wallet: WalletManager | None = None,
        llm: LLMInterface | None = None,
        settings: Settings | None = None,
    ):
        super().__init__(wallet=wallet, llm=llm, settings=settings)

        self.price_feed = PriceFeed(settings=self.settings)
        self.detector = ArbDetector(price_feed=self.price_feed, settings=self.settings)
        self.executor: ArbExecutor | None = None

        self._monitoring = False
        self._monitor_task: asyncio.Task | None = None
        self._auto_execute = False

    async def initialize(self) -> None:
        """Initialize the arbitrage skill."""
        await super().initialize()

        if self.wallet:
            self.executor = ArbExecutor(wallet=self.wallet, settings=self.settings)

        logger.info("arbitrage_skill_initialized")

    async def cleanup(self) -> None:
        """Cleanup resources."""
        if self._monitoring:
            await self.stop_monitoring()
        await self.price_feed.close()
        await super().cleanup()

    async def get_available_actions(self) -> list[str]:
        """Return available actions."""
        return [
            "update_prices",
            "find_opportunities",
            "execute_arb",
            "start_monitoring",
            "stop_monitoring",
        ]

    async def get_context(self) -> str | None:
        """Get current context for decision making."""
        price_stats = self.price_feed.get_stats()
        detector_stats = self.detector.get_stats()
        executor_stats = self.executor.get_stats() if self.executor else {}

        best_opp = self.detector.get_best_opportunity()
        best_opp_str = (
            f"Best opportunity: {best_opp.net_profit_usd} USD profit"
            if best_opp
            else "No opportunities found"
        )

        return f"""Arbitrage Status:
- Monitoring: {self._monitoring}
- Auto-execute: {self._auto_execute}
- {best_opp_str}
- Price feed: {price_stats}
- Detector: {detector_stats}
- Executor: {executor_stats}"""

    async def update_prices(
        self,
        chains: list[str] | None = None,
    ) -> dict[str, Any]:
        """Update prices from all DEXs."""
        if chains is None:
            chains = ["ethereum"]

        await self.price_feed.update_prices(chains=chains)

        return {
            "chains": chains,
            "stats": self.price_feed.get_stats(),
        }

    async def find_opportunities(
        self,
        min_profit_usd: float | None = None,
    ) -> dict[str, Any]:
        """Find arbitrage opportunities."""
        from decimal import Decimal

        min_profit = Decimal(str(min_profit_usd)) if min_profit_usd else None
        opportunities = self.detector.find_opportunities(min_profit_usd=min_profit)

        return {
            "count": len(opportunities),
            "opportunities": [
                {
                    "id": o.id,
                    "pair": f"{o.token_in}/{o.token_out}",
                    "buy_dex": o.buy_dex,
                    "sell_dex": o.sell_dex,
                    "chain": o.chain,
                    "spread_percent": o.spread_percent,
                    "net_profit_usd": float(o.net_profit_usd),
                    "liquidity_ok": o.liquidity_ok,
                }
                for o in opportunities[:10]  # Top 10
            ],
            "stats": self.detector.get_stats(),
        }

    async def execute_arb(
        self,
        opportunity_id: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        """Execute an arbitrage opportunity."""
        if not self.executor:
            return {"error": "Executor not initialized (wallet required)"}

        # Get opportunity
        if opportunity_id:
            opportunities = [
                o for o in self.detector._opportunities
                if o.id == opportunity_id
            ]
            if not opportunities:
                return {"error": f"Opportunity {opportunity_id} not found"}
            opportunity = opportunities[0]
        else:
            opportunity = self.detector.get_best_opportunity()
            if not opportunity:
                return {"error": "No opportunities available"}

        # Validate
        valid, reason = self.detector.validate_opportunity(opportunity)
        if not valid:
            return {"error": f"Opportunity invalid: {reason}"}

        # Execute
        result = await self.executor.execute_arb(opportunity, dry_run=dry_run)

        return {
            "opportunity_id": result.opportunity_id,
            "status": result.status.value,
            "tx_hash": result.tx_hash,
            "profit_usd": float(result.actual_profit_usd) if result.actual_profit_usd else None,
            "gas_usd": float(result.actual_gas_usd) if result.actual_gas_usd else None,
            "error": result.error,
            "dry_run": dry_run,
        }

    async def start_monitoring(
        self,
        chains: list[str] | None = None,
        interval_seconds: int = 10,
        auto_execute: bool = False,
    ) -> dict[str, Any]:
        """Start continuous price monitoring."""
        if self._monitoring:
            return {"error": "Already monitoring"}

        if chains is None:
            chains = ["ethereum"]

        self._monitoring = True
        self._auto_execute = auto_execute

        # Register callback for auto-execution if enabled
        if auto_execute and self.executor:
            async def on_opportunity(opp: ArbOpportunity):
                if opp.is_profitable and opp.liquidity_ok:
                    await self.executor.execute_arb(opp, dry_run=False)

            await self.detector.monitor_opportunities(callback=on_opportunity)

        # Start monitoring task
        self._monitor_task = asyncio.create_task(
            self._monitoring_loop(chains, interval_seconds)
        )

        logger.info(
            "monitoring_started",
            chains=chains,
            interval=interval_seconds,
            auto_execute=auto_execute,
        )

        return {
            "status": "started",
            "chains": chains,
            "interval_seconds": interval_seconds,
            "auto_execute": auto_execute,
        }

    async def _monitoring_loop(
        self,
        chains: list[str],
        interval_seconds: int,
    ) -> None:
        """Internal monitoring loop."""
        while self._monitoring:
            try:
                await self.price_feed.update_prices(chains=chains)
                self.detector.find_opportunities()
                await asyncio.sleep(interval_seconds)
            except Exception as e:
                logger.error("monitoring_error", error=str(e))
                await asyncio.sleep(5)

    async def stop_monitoring(self) -> dict[str, Any]:
        """Stop price monitoring."""
        if not self._monitoring:
            return {"error": "Not monitoring"}

        self._monitoring = False
        self._auto_execute = False

        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
            self._monitor_task = None

        await self.price_feed.stop_monitoring()

        logger.info("monitoring_stopped")

        return {"status": "stopped"}

    def get_opportunities(self) -> list[ArbOpportunity]:
        """Get current opportunities."""
        return self.detector._opportunities.copy()

    def get_execution_history(self, limit: int = 20) -> list[dict]:
        """Get execution history."""
        if not self.executor:
            return []

        return [
            {
                "opportunity_id": r.opportunity_id,
                "status": r.status.value,
                "profit_usd": float(r.actual_profit_usd) if r.actual_profit_usd else None,
                "tx_hash": r.tx_hash,
                "executed_at": r.executed_at.isoformat(),
            }
            for r in self.executor.get_execution_history(limit)
        ]
