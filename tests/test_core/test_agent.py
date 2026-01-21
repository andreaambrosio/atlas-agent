"""Tests for agent module."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from src.core.agent import AtlasAgent, AgentStatus, Action, EarningsReport
from src.core.scheduler import TaskPriority


class TestAtlasAgent:
    """Tests for AtlasAgent class."""

    def test_agent_initialization(self, mock_agent):
        """Test agent initialization."""
        assert mock_agent.status == AgentStatus.STOPPED
        assert mock_agent.wallet is not None
        assert mock_agent.memory is not None
        assert mock_agent.scheduler is not None
        assert mock_agent.llm is not None

    def test_register_skill(self, mock_agent):
        """Test registering a skill."""
        mock_skill = MagicMock()
        mock_skill.name = "test_skill"

        mock_agent.register_skill("test", mock_skill)

        assert "test" in mock_agent.list_skills()
        assert mock_agent.get_skill("test") is mock_skill

    def test_list_skills(self, mock_agent):
        """Test listing skills."""
        skills = mock_agent.list_skills()
        assert isinstance(skills, list)

    @pytest.mark.asyncio
    async def test_start_agent(self, mock_agent):
        """Test starting the agent."""
        await mock_agent.start()

        assert mock_agent.status == AgentStatus.RUNNING
        assert mock_agent._running is True

        # Cleanup
        await mock_agent.stop()

    @pytest.mark.asyncio
    async def test_stop_agent(self, mock_agent):
        """Test stopping the agent."""
        await mock_agent.start()
        await mock_agent.stop()

        assert mock_agent.status == AgentStatus.STOPPED
        assert mock_agent._running is False

    @pytest.mark.asyncio
    async def test_pause_resume(self, mock_agent):
        """Test pausing and resuming the agent."""
        await mock_agent.start()

        await mock_agent.pause()
        assert mock_agent.status == AgentStatus.PAUSED

        await mock_agent.resume()
        assert mock_agent.status == AgentStatus.RUNNING

        await mock_agent.stop()

    def test_get_status(self, mock_agent):
        """Test getting agent status."""
        status = mock_agent.get_status()

        assert "status" in status
        assert "wallet_address" in status
        assert "skills" in status
        assert "action_count" in status

    @pytest.mark.asyncio
    async def test_execute_skill_not_found(self, mock_agent):
        """Test executing a non-existent skill."""
        result = await mock_agent.execute_skill(
            skill_name="nonexistent",
            action_type="test",
            params={},
        )

        assert result.success is False
        assert "not found" in result.error.lower()

    @pytest.mark.asyncio
    async def test_report_earnings(self, mock_agent):
        """Test generating earnings report."""
        report = await mock_agent.report_earnings()

        assert isinstance(report, EarningsReport)
        assert hasattr(report, "total_usd")
        assert hasattr(report, "net_profit_usd")


class TestAction:
    """Tests for Action class."""

    def test_action_creation(self):
        """Test creating an action."""
        action = Action(
            skill="arbitrage",
            action_type="execute_arb",
            params={"opportunity_id": "123"},
            priority=TaskPriority.HIGH,
            confidence=0.9,
            reason="High profit opportunity",
        )

        assert action.skill == "arbitrage"
        assert action.action_type == "execute_arb"
        assert action.priority == TaskPriority.HIGH
        assert action.confidence == 0.9
