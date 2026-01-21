"""Skill base classes for ATLAS SDK."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Awaitable
from enum import Enum


class ActionPriority(Enum):
    """Action priority levels."""
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4


@dataclass
class Action:
    """
    An action that can be executed by a skill.

    Example:
        action = Action(
            name="execute_trade",
            description="Execute an arbitrage trade",
            handler=self.execute_trade,
            priority=ActionPriority.HIGH,
        )
    """
    name: str
    description: str
    handler: Callable[..., Awaitable[Any]]
    priority: ActionPriority = ActionPriority.NORMAL
    required_params: list[str] = field(default_factory=list)
    optional_params: list[str] = field(default_factory=list)
    cooldown_seconds: int = 0


@dataclass
class ActionResult:
    """
    Result of an action execution.

    Example:
        return ActionResult(
            success=True,
            data={"tx_hash": "0x..."},
            profit=42.50,
        )
    """
    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    profit: float | None = None
    gas_cost: float | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    executed_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "data": self.data,
            "profit": self.profit,
            "gas_cost": self.gas_cost,
            "error": self.error,
            "metadata": self.metadata,
            "executed_at": self.executed_at.isoformat(),
        }


class Skill(ABC):
    """
    Base class for ATLAS skills.

    A skill represents a capability of the agent, such as:
    - Arbitrage trading
    - Contract auditing
    - Alpha signal generation

    Example:
        class MyCustomSkill(Skill):
            name = "my_skill"
            description = "My custom trading skill"

            async def initialize(self):
                # Setup resources
                self.api_client = MyAPIClient()

            @action(priority=ActionPriority.HIGH)
            async def find_opportunities(self) -> ActionResult:
                opportunities = await self.api_client.scan()
                return ActionResult(success=True, data={"count": len(opportunities)})

            async def cleanup(self):
                await self.api_client.close()
    """

    # Override these in subclass
    name: str = "base_skill"
    description: str = "Base skill class"
    version: str = "1.0.0"

    def __init__(self):
        self._actions: dict[str, Action] = {}
        self._initialized = False
        self._last_action_time: dict[str, datetime] = {}

        # Discover actions from methods decorated with @action
        for attr_name in dir(self):
            attr = getattr(self, attr_name)
            if hasattr(attr, "_action_config"):
                config = attr._action_config
                self._actions[config["name"]] = Action(
                    name=config["name"],
                    description=config.get("description", ""),
                    handler=attr,
                    priority=config.get("priority", ActionPriority.NORMAL),
                    required_params=config.get("required_params", []),
                    optional_params=config.get("optional_params", []),
                    cooldown_seconds=config.get("cooldown_seconds", 0),
                )

    @abstractmethod
    async def initialize(self) -> None:
        """
        Initialize the skill.
        Called once when the agent starts.
        """
        pass

    async def cleanup(self) -> None:
        """
        Cleanup the skill.
        Called when the agent stops.
        """
        pass

    def get_actions(self) -> list[str]:
        """Get list of available action names."""
        return list(self._actions.keys())

    def get_action(self, name: str) -> Action | None:
        """Get action by name."""
        return self._actions.get(name)

    async def execute(self, action_name: str, params: dict | None = None) -> ActionResult:
        """Execute an action by name."""
        action = self._actions.get(action_name)

        if not action:
            return ActionResult(
                success=False,
                error=f"Action not found: {action_name}",
            )

        # Check cooldown
        if action.cooldown_seconds > 0:
            last_time = self._last_action_time.get(action_name)
            if last_time:
                elapsed = (datetime.utcnow() - last_time).total_seconds()
                if elapsed < action.cooldown_seconds:
                    return ActionResult(
                        success=False,
                        error=f"Action on cooldown. Wait {action.cooldown_seconds - elapsed:.0f}s",
                    )

        # Validate required params
        params = params or {}
        for param in action.required_params:
            if param not in params:
                return ActionResult(
                    success=False,
                    error=f"Missing required parameter: {param}",
                )

        # Execute
        try:
            result = await action.handler(**params)
            self._last_action_time[action_name] = datetime.utcnow()

            if not isinstance(result, ActionResult):
                result = ActionResult(success=True, data={"result": result})

            return result

        except Exception as e:
            return ActionResult(
                success=False,
                error=str(e),
            )

    async def get_context(self) -> str:
        """
        Get current context for LLM decision making.
        Override to provide skill-specific context.
        """
        return f"{self.name}: No specific context"

    def __repr__(self) -> str:
        return f"<Skill name={self.name} actions={list(self._actions.keys())}>"


def action(
    name: str | None = None,
    description: str = "",
    priority: ActionPriority = ActionPriority.NORMAL,
    required_params: list[str] | None = None,
    optional_params: list[str] | None = None,
    cooldown_seconds: int = 0,
):
    """
    Decorator to mark a method as a skill action.

    Example:
        class MySkill(Skill):
            @action(
                name="scan",
                description="Scan for opportunities",
                priority=ActionPriority.HIGH,
                cooldown_seconds=30,
            )
            async def scan_opportunities(self) -> ActionResult:
                # Implementation
                return ActionResult(success=True)
    """
    def decorator(func: Callable) -> Callable:
        func._action_config = {
            "name": name or func.__name__,
            "description": description or func.__doc__ or "",
            "priority": priority,
            "required_params": required_params or [],
            "optional_params": optional_params or [],
            "cooldown_seconds": cooldown_seconds,
        }
        return func
    return decorator


# === Pre-built Skill Templates ===

class ArbitrageSkillBase(Skill):
    """Base class for arbitrage skills."""

    name = "arbitrage_base"
    description = "Base arbitrage skill"

    async def initialize(self):
        self.min_profit_usd = 10
        self.max_slippage_bps = 50

    @action(description="Scan for arbitrage opportunities")
    async def scan_opportunities(self) -> ActionResult:
        raise NotImplementedError

    @action(description="Execute an arbitrage trade", priority=ActionPriority.HIGH)
    async def execute_trade(self, opportunity_id: str) -> ActionResult:
        raise NotImplementedError


class AuditSkillBase(Skill):
    """Base class for audit skills."""

    name = "audit_base"
    description = "Base audit skill"

    async def initialize(self):
        self.min_severity = "medium"

    @action(description="Scan a contract for vulnerabilities")
    async def scan_contract(self, address: str, chain: str = "ethereum") -> ActionResult:
        raise NotImplementedError

    @action(description="Submit a finding to bounty platform")
    async def submit_finding(self, finding_id: str) -> ActionResult:
        raise NotImplementedError


class AlphaSkillBase(Skill):
    """Base class for alpha generation skills."""

    name = "alpha_base"
    description = "Base alpha generation skill"

    async def initialize(self):
        self.min_confidence = 0.7

    @action(description="Generate trading signals")
    async def generate_signals(self) -> ActionResult:
        raise NotImplementedError

    @action(description="Publish a signal")
    async def publish_signal(self, signal_id: str) -> ActionResult:
        raise NotImplementedError
