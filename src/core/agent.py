"""Main agent orchestrator for ATLAS."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.llm import LLMInterface
from src.core.memory import ActionResult, AgentMemory
from src.core.scheduler import TaskPriority, TaskScheduler
from src.core.wallet import WalletManager

logger = structlog.get_logger()


class AgentStatus(Enum):
    """Agent operational status."""

    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"


@dataclass
class Action:
    """An action to be executed by the agent."""

    skill: str
    action_type: str
    params: dict[str, Any]
    priority: TaskPriority = TaskPriority.NORMAL
    confidence: float = 0.0
    reason: str = ""


@dataclass
class EarningsReport:
    """Summary of agent earnings."""

    total_usd: Decimal
    by_skill: dict[str, Decimal]
    by_chain: dict[str, Decimal]
    period_start: datetime
    period_end: datetime
    transaction_count: int
    gas_spent_usd: Decimal
    net_profit_usd: Decimal


class AtlasAgent:
    """Main agent orchestrator that coordinates all skills and components."""

    def __init__(
        self,
        settings: Settings | None = None,
        wallet: WalletManager | None = None,
        memory: AgentMemory | None = None,
        scheduler: TaskScheduler | None = None,
        llm: LLMInterface | None = None,
    ):
        self.settings = settings or get_settings()
        self.wallet = wallet or WalletManager(settings=self.settings)
        self.memory = memory or AgentMemory(settings=self.settings)
        self.scheduler = scheduler or TaskScheduler(settings=self.settings)
        self.llm = llm or LLMInterface(settings=self.settings)

        self.status = AgentStatus.STOPPED
        self._running = False
        self._skills: dict[str, Any] = {}
        self._action_history: list[ActionResult] = []

        logger.info(
            "agent_initialized",
            wallet_address=self.wallet.address,
        )

    def register_skill(self, name: str, skill: Any) -> None:
        """Register a skill with the agent."""
        self._skills[name] = skill
        logger.info("skill_registered", skill=name)

    def get_skill(self, name: str) -> Any:
        """Get a registered skill by name."""
        return self._skills.get(name)

    def list_skills(self) -> list[str]:
        """List all registered skills."""
        return list(self._skills.keys())

    async def start(self) -> None:
        """Start the agent."""
        if self._running:
            logger.warning("agent_already_running")
            return

        self.status = AgentStatus.STARTING
        logger.info("agent_starting")

        # Initialize skills
        for name, skill in self._skills.items():
            if hasattr(skill, "initialize"):
                await skill.initialize()
                logger.debug("skill_initialized", skill=name)

        # Start scheduler in background
        asyncio.create_task(self.scheduler.run())

        self.status = AgentStatus.RUNNING
        self._running = True
        logger.info("agent_started", wallet=self.wallet.address)

        # Start simulation loop if in simulation mode
        if self.settings.simulation_mode:
            from src.core.simulation import run_simulation_loop
            asyncio.create_task(run_simulation_loop(self, interval=8))
            logger.info("simulation_mode_enabled")

    async def stop(self) -> None:
        """Stop the agent."""
        if not self._running:
            logger.warning("agent_not_running")
            return

        logger.info("agent_stopping")
        self._running = False

        # Stop scheduler
        await self.scheduler.stop()

        # Cleanup skills
        for name, skill in self._skills.items():
            if hasattr(skill, "cleanup"):
                await skill.cleanup()
                logger.debug("skill_cleanup", skill=name)

        self.status = AgentStatus.STOPPED
        logger.info("agent_stopped")

    async def pause(self) -> None:
        """Pause the agent (stops executing new actions)."""
        if self.status != AgentStatus.RUNNING:
            return
        self.status = AgentStatus.PAUSED
        logger.info("agent_paused")

    async def resume(self) -> None:
        """Resume the agent from paused state."""
        if self.status != AgentStatus.PAUSED:
            return
        self.status = AgentStatus.RUNNING
        logger.info("agent_resumed")

    async def run(self) -> None:
        """Main agent loop - runs continuously."""
        await self.start()

        while self._running:
            try:
                if self.status != AgentStatus.RUNNING:
                    await asyncio.sleep(1)
                    continue

                # Decide next action
                action = await self.decide_next_action()

                if action:
                    # Execute the action
                    result = await self.execute_skill(
                        skill_name=action.skill,
                        action_type=action.action_type,
                        params=action.params,
                    )

                    # Store result in memory
                    await self.memory.store_action_result(result)
                    self._action_history.append(result)

                    # Log outcome
                    if result.success:
                        logger.info(
                            "action_success",
                            skill=action.skill,
                            action=action.action_type,
                            profit=result.profit,
                        )
                    else:
                        logger.warning(
                            "action_failed",
                            skill=action.skill,
                            action=action.action_type,
                            error=result.error,
                        )

                # Wait before next iteration
                await asyncio.sleep(self.settings.agent_check_interval_seconds)

            except Exception as e:
                logger.error("agent_loop_error", error=str(e))
                self.status = AgentStatus.ERROR
                await asyncio.sleep(30)  # Wait before retry
                self.status = AgentStatus.RUNNING

    async def execute_skill(
        self,
        skill_name: str,
        action_type: str,
        params: dict[str, Any],
    ) -> ActionResult:
        """Execute a specific skill action."""
        skill = self._skills.get(skill_name)

        if not skill:
            return ActionResult(
                success=False,
                action_type=action_type,
                skill=skill_name,
                params=params,
                result={},
                error=f"Skill not found: {skill_name}",
            )

        try:
            # Get the action method from the skill
            action_method = getattr(skill, action_type, None)
            if not action_method:
                return ActionResult(
                    success=False,
                    action_type=action_type,
                    skill=skill_name,
                    params=params,
                    result={},
                    error=f"Action not found: {action_type}",
                )

            # Execute the action
            result = await action_method(**params)

            return ActionResult(
                success=True,
                action_type=action_type,
                skill=skill_name,
                params=params,
                result=result if isinstance(result, dict) else {"result": result},
                profit=result.get("profit") if isinstance(result, dict) else None,
                gas_cost=result.get("gas_cost") if isinstance(result, dict) else None,
            )

        except Exception as e:
            logger.error(
                "skill_execution_error",
                skill=skill_name,
                action=action_type,
                error=str(e),
            )
            return ActionResult(
                success=False,
                action_type=action_type,
                skill=skill_name,
                params=params,
                result={},
                error=str(e),
            )

    async def decide_next_action(self) -> Action | None:
        """Use LLM to decide what to do next based on current state."""
        # Gather context
        context = await self._build_decision_context()

        if not context:
            return None

        # Get available actions from skills
        available_actions = []
        for skill_name, skill in self._skills.items():
            if hasattr(skill, "get_available_actions"):
                actions = await skill.get_available_actions()
                for action in actions:
                    available_actions.append(f"{skill_name}.{action}")

        if not available_actions:
            return None

        # Use LLM to decide
        try:
            decision = await self.llm.decide_action(
                context=context,
                available_actions=available_actions,
            )

            if not decision or not decision.get("action"):
                return None

            # Parse the action
            action_parts = decision["action"].split(".", 1)
            if len(action_parts) != 2:
                return None

            skill_name, action_type = action_parts

            return Action(
                skill=skill_name,
                action_type=action_type,
                params=decision.get("params", {}),
                priority=TaskPriority[decision.get("priority", "NORMAL").upper()],
                confidence=decision.get("confidence", 0.5),
                reason=decision.get("reason", ""),
            )

        except Exception as e:
            logger.error("decision_error", error=str(e))
            return None

    async def _build_decision_context(self) -> str:
        """Build context string for LLM decision making."""
        context_parts = []

        # Wallet balances
        try:
            eth_balance = await self.wallet.get_balance("ethereum")
            context_parts.append(f"Wallet Balance (ETH): {eth_balance}")
        except Exception:
            pass

        # Recent action history
        if self._action_history:
            recent = self._action_history[-5:]
            history_str = "\n".join(
                f"- {r.skill}.{r.action_type}: {'Success' if r.success else 'Failed'}"
                for r in recent
            )
            context_parts.append(f"Recent Actions:\n{history_str}")

        # Get relevant memories
        if self._action_history:
            last_action = self._action_history[-1]
            memories = await self.memory.get_context_for_decision(
                f"After {last_action.skill} {last_action.action_type}"
            )
            if memories:
                context_parts.append(f"Relevant Experience:\n{memories}")

        # Skill-specific context
        for skill_name, skill in self._skills.items():
            if hasattr(skill, "get_context"):
                try:
                    skill_context = await skill.get_context()
                    if skill_context:
                        context_parts.append(f"{skill_name} Context:\n{skill_context}")
                except Exception:
                    pass

        return "\n\n".join(context_parts) if context_parts else ""

    async def report_earnings(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> EarningsReport:
        """Generate an earnings report for the specified period."""
        if end_date is None:
            end_date = datetime.utcnow()
        if start_date is None:
            start_date = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)

        # Filter actions in period
        period_actions = [
            a
            for a in self._action_history
            if start_date <= a.created_at <= end_date and a.success
        ]

        # Calculate totals
        total_profit = Decimal("0")
        total_gas = Decimal("0")
        by_skill: dict[str, Decimal] = {}
        by_chain: dict[str, Decimal] = {}

        for action in period_actions:
            if action.profit:
                profit = Decimal(str(action.profit))
                total_profit += profit
                by_skill[action.skill] = by_skill.get(action.skill, Decimal("0")) + profit

            if action.gas_cost:
                total_gas += Decimal(str(action.gas_cost))

            chain = action.params.get("chain", "ethereum")
            by_chain[chain] = by_chain.get(chain, Decimal("0")) + Decimal(
                str(action.profit or 0)
            )

        return EarningsReport(
            total_usd=total_profit,
            by_skill=by_skill,
            by_chain=by_chain,
            period_start=start_date,
            period_end=end_date,
            transaction_count=len(period_actions),
            gas_spent_usd=total_gas,
            net_profit_usd=total_profit - total_gas,
        )

    def get_status(self) -> dict[str, Any]:
        """Get current agent status."""
        return {
            "status": self.status.value,
            "wallet_address": self.wallet.address,
            "skills": self.list_skills(),
            "action_count": len(self._action_history),
            "scheduler_stats": self.scheduler.get_stats(),
            "memory_count": self.memory.count(),
        }
