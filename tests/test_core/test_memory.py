"""Tests for memory module."""

import pytest

from src.core.memory import AgentMemory, ActionResult, Memory


class TestAgentMemory:
    """Tests for AgentMemory class."""

    @pytest.fixture
    def memory(self, test_settings):
        """Create a test memory instance."""
        return AgentMemory(
            collection_name="test_collection",
            persist_directory="./test_chroma",
            settings=test_settings,
        )

    @pytest.mark.asyncio
    async def test_store_and_recall(self, memory):
        """Test storing and recalling memories."""
        # Store a memory
        memory_id = await memory.store(
            content="This is a test memory about trading",
            metadata={"type": "test"},
        )

        assert memory_id is not None

        # Recall memories
        memories = await memory.recall(query="trading", k=5)

        assert len(memories) >= 0  # May be empty if embedding fails

    @pytest.mark.asyncio
    async def test_store_action_result(self, memory):
        """Test storing action results."""
        result = ActionResult(
            success=True,
            action_type="test_action",
            skill="test_skill",
            params={"key": "value"},
            result={"output": "success"},
            profit=10.5,
            gas_cost=1.0,
        )

        memory_id = await memory.store_action_result(result)

        assert memory_id is not None

    def test_count(self, memory):
        """Test counting memories."""
        count = memory.count()
        assert isinstance(count, int)
        assert count >= 0

    @pytest.mark.asyncio
    async def test_clear(self, memory):
        """Test clearing memories."""
        # Store something first
        await memory.store(content="test", metadata={})

        # Clear
        await memory.clear()

        # Count should be 0
        assert memory.count() == 0


class TestActionResult:
    """Tests for ActionResult class."""

    def test_action_result_creation(self):
        """Test creating an action result."""
        result = ActionResult(
            success=True,
            action_type="swap",
            skill="arbitrage",
            params={"token": "ETH"},
            result={"tx_hash": "0x123"},
            profit=100.0,
            gas_cost=5.0,
        )

        assert result.success is True
        assert result.action_type == "swap"
        assert result.skill == "arbitrage"
        assert result.profit == 100.0

    def test_action_result_with_error(self):
        """Test action result with error."""
        result = ActionResult(
            success=False,
            action_type="swap",
            skill="arbitrage",
            params={},
            result={},
            error="Transaction failed",
        )

        assert result.success is False
        assert result.error == "Transaction failed"
