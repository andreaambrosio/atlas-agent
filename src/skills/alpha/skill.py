"""Alpha generation skill for ATLAS agent."""

import asyncio
from decimal import Decimal
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.llm import LLMInterface
from src.core.wallet import WalletManager
from src.skills.alpha.monitors import WhaleMonitor
from src.skills.alpha.publisher import AlphaPublisher, PublishChannel
from src.skills.alpha.signals import Signal, SignalConfidence, SignalGenerator, SignalType
from src.skills.base import BaseSkill

logger = structlog.get_logger()


class AlphaSkill(BaseSkill):
    """Alpha generation and publishing skill."""

    name = "alpha"
    description = "Generates and publishes on-chain alpha signals"

    def __init__(
        self,
        wallet: WalletManager | None = None,
        llm: LLMInterface | None = None,
        settings: Settings | None = None,
    ):
        super().__init__(wallet=wallet, llm=llm, settings=settings)

        self.whale_monitor = WhaleMonitor(settings=self.settings)
        self.signal_generator = SignalGenerator(llm=self.llm, settings=self.settings)
        self.publisher = AlphaPublisher(settings=self.settings)

        self._monitoring = False
        self._monitor_task: asyncio.Task | None = None
        self._auto_publish = False

    async def initialize(self) -> None:
        """Initialize the alpha skill."""
        await super().initialize()
        logger.info("alpha_skill_initialized")

    async def cleanup(self) -> None:
        """Cleanup resources."""
        if self._monitoring:
            await self.stop_monitoring()
        await self.whale_monitor.close()
        await self.publisher.close()
        await super().cleanup()

    async def get_available_actions(self) -> list[str]:
        """Return available actions."""
        return [
            "monitor_whales",
            "generate_signal",
            "publish",
            "start_monitoring",
            "stop_monitoring",
        ]

    async def get_context(self) -> str | None:
        """Get current context for decision making."""
        whale_stats = self.whale_monitor.get_stats()
        signal_stats = self.signal_generator.get_stats()
        pub_stats = self.publisher.get_stats()

        unpublished = self.signal_generator.filter_signals(published=False)

        return f"""Alpha Status:
- Monitoring: {self._monitoring}
- Auto-publish: {self._auto_publish}
- Unpublished signals: {len(unpublished)}
- Whale monitor: {whale_stats}
- Signal generator: {signal_stats}
- Publisher: {pub_stats}"""

    async def monitor_whales(
        self,
        chain: str = "ethereum",
        limit: int = 20,
    ) -> dict[str, Any]:
        """Fetch and analyze whale moves."""
        moves = await self.whale_monitor.fetch_whale_transactions(
            chain=chain,
            limit=limit,
        )

        significant_moves = [m for m in moves if m.is_significant]

        return {
            "total_moves": len(moves),
            "significant_moves": len(significant_moves),
            "moves": [
                {
                    "wallet": m.wallet_label or m.wallet_address[:10] + "...",
                    "type": m.move_type.value,
                    "token": m.token,
                    "amount_usd": float(m.amount_usd),
                    "tx_hash": m.tx_hash[:16] + "...",
                }
                for m in significant_moves[:10]
            ],
            "stats": self.whale_monitor.get_stats(),
        }

    async def generate_signal(
        self,
        from_latest_moves: bool = True,
        market_context: str = "",
    ) -> dict[str, Any]:
        """Generate signals from whale data."""
        if from_latest_moves:
            moves = self.whale_monitor.get_recent_moves(
                limit=10,
                min_usd=Decimal("100000"),
            )
        else:
            # Fetch fresh data
            moves = await self.whale_monitor.fetch_whale_transactions(limit=20)
            moves = [m for m in moves if m.is_significant]

        if not moves:
            return {"error": "No significant whale moves to analyze"}

        signals = []
        for move in moves[:5]:  # Analyze top 5
            signal = await self.signal_generator.generate_from_whale_move(
                move=move,
                market_context=market_context,
            )
            if signal:
                signals.append(signal)

        # Also check for patterns
        pattern_signal = await self.signal_generator.generate_from_multiple_moves(
            moves=moves,
            market_context=market_context,
        )
        if pattern_signal:
            signals.append(pattern_signal)

        return {
            "signals_generated": len(signals),
            "signals": [
                {
                    "id": s.id,
                    "type": s.signal_type.value,
                    "token": s.token,
                    "confidence": s.confidence.value,
                    "reasoning": s.reasoning[:100] + "..." if len(s.reasoning) > 100 else s.reasoning,
                }
                for s in signals
            ],
            "stats": self.signal_generator.get_stats(),
        }

    async def publish(
        self,
        signal_id: str | None = None,
        channels: list[str] | None = None,
        min_confidence: str = "medium",
    ) -> dict[str, Any]:
        """Publish signals."""
        # Parse channels
        if channels:
            pub_channels = [PublishChannel(c) for c in channels]
        else:
            pub_channels = None

        # Get signals to publish
        if signal_id:
            signals = [
                s for s in self.signal_generator._signals
                if s.id == signal_id
            ]
            if not signals:
                return {"error": f"Signal {signal_id} not found"}
        else:
            # Get unpublished signals above confidence threshold
            confidence = SignalConfidence[min_confidence.upper()]
            signals = self.signal_generator.filter_signals(
                published=False,
                min_confidence=confidence,
            )

        if not signals:
            return {"error": "No signals to publish"}

        # Publish
        result = await self.publisher.broadcast(signals, pub_channels)

        return {
            "published": result["published"],
            "failed": result["failed"],
            "channels": self.publisher.get_available_channels(),
            "stats": self.publisher.get_stats(),
        }

    async def start_monitoring(
        self,
        chains: list[str] | None = None,
        interval_seconds: int = 60,
        auto_publish: bool = False,
    ) -> dict[str, Any]:
        """Start continuous monitoring and signal generation."""
        if self._monitoring:
            return {"error": "Already monitoring"}

        if chains is None:
            chains = ["ethereum"]

        self._monitoring = True
        self._auto_publish = auto_publish

        # Start monitoring task
        self._monitor_task = asyncio.create_task(
            self._monitoring_loop(chains, interval_seconds)
        )

        logger.info(
            "alpha_monitoring_started",
            chains=chains,
            interval=interval_seconds,
            auto_publish=auto_publish,
        )

        return {
            "status": "started",
            "chains": chains,
            "interval_seconds": interval_seconds,
            "auto_publish": auto_publish,
            "channels": self.publisher.get_available_channels(),
        }

    async def _monitoring_loop(
        self,
        chains: list[str],
        interval_seconds: int,
    ) -> None:
        """Internal monitoring loop."""
        while self._monitoring:
            try:
                # Fetch whale data
                for chain in chains:
                    moves = await self.whale_monitor.fetch_whale_transactions(
                        chain=chain,
                        limit=20,
                    )

                    # Generate signals for significant moves
                    for move in moves:
                        if move.is_significant:
                            signal = await self.signal_generator.generate_from_whale_move(move)

                            # Auto-publish if enabled and signal is high confidence
                            if signal and self._auto_publish:
                                if signal.confidence in [SignalConfidence.HIGH, SignalConfidence.VERY_HIGH]:
                                    await self.publisher.publish(signal)

                await asyncio.sleep(interval_seconds)

            except Exception as e:
                logger.error("monitoring_error", error=str(e))
                await asyncio.sleep(10)

    async def stop_monitoring(self) -> dict[str, Any]:
        """Stop monitoring."""
        if not self._monitoring:
            return {"error": "Not monitoring"}

        self._monitoring = False
        self._auto_publish = False

        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
            self._monitor_task = None

        await self.whale_monitor.stop_monitoring()

        logger.info("alpha_monitoring_stopped")

        return {"status": "stopped"}

    def get_signals(
        self,
        signal_type: str | None = None,
        published: bool | None = None,
        limit: int = 20,
    ) -> list[dict]:
        """Get signals."""
        type_filter = SignalType(signal_type) if signal_type else None

        signals = self.signal_generator.filter_signals(
            signal_type=type_filter,
            published=published,
        )

        return [
            {
                "id": s.id,
                "type": s.signal_type.value,
                "token": s.token,
                "chain": s.chain,
                "confidence": s.confidence.value,
                "reasoning": s.reasoning,
                "published": s.published,
                "created_at": s.created_at.isoformat(),
            }
            for s in signals[:limit]
        ]

    def get_formatted_signal(self, signal_id: str) -> str | None:
        """Get a formatted signal message."""
        for signal in self.signal_generator._signals:
            if signal.id == signal_id:
                return signal.to_message()
        return None
