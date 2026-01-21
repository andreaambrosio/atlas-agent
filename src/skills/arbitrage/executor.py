"""Arbitrage execution engine."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.wallet import WalletManager
from src.skills.arbitrage.detector import ArbOpportunity

logger = structlog.get_logger()


class ExecutionStatus(Enum):
    """Status of an arbitrage execution."""

    PENDING = "pending"
    SIMULATING = "simulating"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    REVERTED = "reverted"


@dataclass
class ArbResult:
    """Result of an arbitrage execution."""

    opportunity_id: str
    status: ExecutionStatus
    tx_hash: str | None = None
    actual_profit_usd: Decimal | None = None
    actual_gas_usd: Decimal | None = None
    slippage_percent: float | None = None
    error: str | None = None
    executed_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None

    @property
    def was_successful(self) -> bool:
        return self.status == ExecutionStatus.COMPLETED and (
            self.actual_profit_usd is not None and self.actual_profit_usd > 0
        )


class ArbExecutor:
    """Executes arbitrage trades."""

    # DEX router addresses
    DEX_ROUTERS = {
        "ethereum": {
            "uniswap_v3": "0xE592427A0AEce92De3Edee1F18E0157C05861564",
            "uniswap_v2": "0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
            "sushiswap": "0xd9e1cE17f2641f24aE83637ab66a2cca9C378B9F",
        },
        "arbitrum": {
            "uniswap_v3": "0xE592427A0AEce92De3Edee1F18E0157C05861564",
            "sushiswap": "0x1b02dA8Cb0d097eB8D57A175b88c7D8b47997506",
        },
        "base": {
            "uniswap_v3": "0x2626664c2603336E57B271c5C0b26F421741e481",
        },
    }

    # Maximum slippage tolerance
    MAX_SLIPPAGE = 0.5  # 0.5%

    def __init__(
        self,
        wallet: WalletManager,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.wallet = wallet
        self._executions: list[ArbResult] = []
        self._use_flashbots = bool(self.settings.flashbots_signing_key)

    async def execute_arb(
        self,
        opportunity: ArbOpportunity,
        dry_run: bool = False,
    ) -> ArbResult:
        """Execute an arbitrage opportunity."""
        result = ArbResult(
            opportunity_id=opportunity.id,
            status=ExecutionStatus.PENDING,
        )

        try:
            # Validate opportunity is still valid
            logger.info(
                "executing_arb",
                opportunity_id=opportunity.id,
                chain=opportunity.chain,
                profit=str(opportunity.net_profit_usd),
                dry_run=dry_run,
            )

            # Step 1: Simulate the trade
            result.status = ExecutionStatus.SIMULATING
            simulation = await self._simulate_trade(opportunity)

            if not simulation["success"]:
                result.status = ExecutionStatus.FAILED
                result.error = simulation.get("error", "Simulation failed")
                return result

            # Check if simulated profit is acceptable
            simulated_profit = simulation.get("profit", Decimal("0"))
            if simulated_profit < opportunity.net_profit_usd * Decimal("0.8"):
                result.status = ExecutionStatus.FAILED
                result.error = f"Simulated profit too low: {simulated_profit}"
                return result

            if dry_run:
                result.status = ExecutionStatus.COMPLETED
                result.actual_profit_usd = simulated_profit
                result.actual_gas_usd = simulation.get("gas", Decimal("0"))
                logger.info("dry_run_complete", profit=str(simulated_profit))
                return result

            # Step 2: Execute the trade
            result.status = ExecutionStatus.EXECUTING

            if self._use_flashbots:
                tx_result = await self._execute_via_flashbots(opportunity)
            else:
                tx_result = await self._execute_direct(opportunity)

            if tx_result["success"]:
                result.status = ExecutionStatus.COMPLETED
                result.tx_hash = tx_result.get("tx_hash")
                result.actual_profit_usd = tx_result.get("profit", Decimal("0"))
                result.actual_gas_usd = tx_result.get("gas", Decimal("0"))
                result.slippage_percent = tx_result.get("slippage", 0)
                result.completed_at = datetime.utcnow()

                logger.info(
                    "arb_executed",
                    tx_hash=result.tx_hash,
                    profit=str(result.actual_profit_usd),
                )
            else:
                if tx_result.get("reverted"):
                    result.status = ExecutionStatus.REVERTED
                else:
                    result.status = ExecutionStatus.FAILED
                result.error = tx_result.get("error", "Execution failed")

        except Exception as e:
            result.status = ExecutionStatus.FAILED
            result.error = str(e)
            logger.error("arb_execution_error", error=str(e))

        self._executions.append(result)
        return result

    async def _simulate_trade(
        self,
        opportunity: ArbOpportunity,
    ) -> dict[str, Any]:
        """Simulate the arbitrage trade."""
        # In production, this would use eth_call to simulate the transaction
        # For now, return a mock simulation result

        logger.debug("simulating_trade", opportunity_id=opportunity.id)

        # Mock simulation - in reality would call the contracts
        return {
            "success": True,
            "profit": opportunity.net_profit_usd * Decimal("0.95"),  # Assume 5% slippage
            "gas": opportunity.estimated_gas_usd,
            "output_amount": opportunity.amount_out * Decimal("0.995"),
        }

    async def _execute_direct(
        self,
        opportunity: ArbOpportunity,
    ) -> dict[str, Any]:
        """Execute trade directly (vulnerable to frontrunning)."""
        logger.debug("executing_direct", opportunity_id=opportunity.id)

        # Get router addresses
        buy_router = self.DEX_ROUTERS.get(opportunity.chain, {}).get(opportunity.buy_dex)
        sell_router = self.DEX_ROUTERS.get(opportunity.chain, {}).get(opportunity.sell_dex)

        if not buy_router or not sell_router:
            return {
                "success": False,
                "error": f"Router not found for {opportunity.buy_dex} or {opportunity.sell_dex}",
            }

        # In production, this would:
        # 1. Build the swap calldata for buying on buy_dex
        # 2. Build the swap calldata for selling on sell_dex
        # 3. Bundle into atomic transaction (or use flashloan)
        # 4. Submit via wallet.send_transaction

        # For now, return mock result
        return {
            "success": True,
            "tx_hash": "0x" + "a" * 64,  # Mock tx hash
            "profit": opportunity.net_profit_usd * Decimal("0.9"),
            "gas": opportunity.estimated_gas_usd * Decimal("1.1"),
            "slippage": 0.3,
        }

    async def _execute_via_flashbots(
        self,
        opportunity: ArbOpportunity,
    ) -> dict[str, Any]:
        """Execute trade via Flashbots (frontrunning protected)."""
        logger.debug("executing_flashbots", opportunity_id=opportunity.id)

        if not self._use_flashbots:
            return {
                "success": False,
                "error": "Flashbots not configured",
            }

        # In production, this would:
        # 1. Build the bundle of transactions
        # 2. Sign with Flashbots key
        # 3. Submit to Flashbots relay
        # 4. Wait for inclusion

        # For now, return mock result
        return {
            "success": True,
            "tx_hash": "0x" + "b" * 64,  # Mock tx hash
            "profit": opportunity.net_profit_usd * Decimal("0.95"),
            "gas": opportunity.estimated_gas_usd,
            "slippage": 0.1,
        }

    async def build_swap_calldata(
        self,
        dex: str,
        chain: str,
        token_in: str,
        token_out: str,
        amount_in: Decimal,
        min_amount_out: Decimal,
    ) -> bytes:
        """Build swap transaction calldata."""
        # This would encode the swap function call for the specific DEX
        # For Uniswap V3: exactInputSingle
        # For Uniswap V2/Sushi: swapExactTokensForTokens

        # Placeholder
        return b""

    def get_execution_history(
        self,
        limit: int = 50,
        successful_only: bool = False,
    ) -> list[ArbResult]:
        """Get execution history."""
        executions = self._executions.copy()

        if successful_only:
            executions = [e for e in executions if e.was_successful]

        return executions[-limit:]

    def get_stats(self) -> dict[str, Any]:
        """Get executor statistics."""
        if not self._executions:
            return {
                "total_executions": 0,
                "successful": 0,
                "failed": 0,
                "total_profit_usd": 0,
                "total_gas_usd": 0,
            }

        successful = [e for e in self._executions if e.was_successful]
        total_profit = sum(e.actual_profit_usd or 0 for e in successful)
        total_gas = sum(e.actual_gas_usd or 0 for e in self._executions if e.actual_gas_usd)

        return {
            "total_executions": len(self._executions),
            "successful": len(successful),
            "failed": len(self._executions) - len(successful),
            "total_profit_usd": float(total_profit),
            "total_gas_usd": float(total_gas),
            "net_profit_usd": float(total_profit - total_gas),
            "success_rate": len(successful) / len(self._executions) * 100 if self._executions else 0,
            "using_flashbots": self._use_flashbots,
        }
