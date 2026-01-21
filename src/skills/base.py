"""Base skill class for ATLAS agent."""

from abc import ABC, abstractmethod
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.llm import LLMInterface
from src.core.wallet import WalletManager

logger = structlog.get_logger()


class BaseSkill(ABC):
    """Base class for all agent skills."""

    name: str = "base"
    description: str = "Base skill"

    def __init__(
        self,
        wallet: WalletManager | None = None,
        llm: LLMInterface | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.wallet = wallet
        self.llm = llm
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the skill. Override in subclass if needed."""
        self._initialized = True
        logger.info("skill_initialized", skill=self.name)

    async def cleanup(self) -> None:
        """Cleanup the skill. Override in subclass if needed."""
        self._initialized = False
        logger.info("skill_cleanup", skill=self.name)

    @abstractmethod
    async def get_available_actions(self) -> list[str]:
        """Return list of available actions this skill can perform."""
        pass

    async def get_context(self) -> str | None:
        """Get current context for this skill. Override in subclass."""
        return None

    def is_initialized(self) -> bool:
        """Check if skill is initialized."""
        return self._initialized

    def get_info(self) -> dict[str, Any]:
        """Get skill information."""
        return {
            "name": self.name,
            "description": self.description,
            "initialized": self._initialized,
        }
