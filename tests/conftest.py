"""Pytest configuration and fixtures."""

import asyncio
from typing import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient

from src.config import Settings
from src.core.agent import AtlasAgent
from src.core.llm import LLMInterface
from src.core.memory import AgentMemory
from src.core.scheduler import TaskScheduler
from src.core.wallet import WalletManager


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def test_settings() -> Settings:
    """Create test settings."""
    return Settings(
        database_url="sqlite+aiosqlite:///./test.db",
        redis_url="redis://localhost:6379",
        ethereum_rpc_url="https://eth-mainnet.mock.com",
        etherscan_api_key="test_key",
        openai_api_key="test_key",
        wallet_private_key="0x" + "a" * 64,  # Test private key
        llm_provider="openai",
        llm_model="gpt-4-turbo-preview",
    )


@pytest.fixture
def mock_wallet(test_settings: Settings) -> WalletManager:
    """Create a mock wallet manager."""
    wallet = WalletManager(
        private_key="0x" + "a" * 64,
        settings=test_settings,
    )
    return wallet


@pytest.fixture
def mock_llm(test_settings: Settings) -> LLMInterface:
    """Create a mock LLM interface."""
    llm = LLMInterface(settings=test_settings)

    # Mock the LLM methods
    async def mock_complete(*args, **kwargs):
        return "Mock response"

    async def mock_complete_json(*args, **kwargs):
        return {"action": "test", "reason": "test", "params": {}, "confidence": 0.8}

    llm.complete = AsyncMock(side_effect=mock_complete)
    llm.complete_json = AsyncMock(side_effect=mock_complete_json)

    return llm


@pytest.fixture
def mock_memory(test_settings: Settings) -> AgentMemory:
    """Create a mock memory system."""
    # Use in-memory ChromaDB
    memory = AgentMemory(
        collection_name="test_memory",
        persist_directory="./test_chroma_db",
        settings=test_settings,
    )
    return memory


@pytest.fixture
def mock_scheduler(test_settings: Settings) -> TaskScheduler:
    """Create a mock scheduler."""
    scheduler = TaskScheduler(settings=test_settings)
    return scheduler


@pytest.fixture
def mock_agent(
    test_settings: Settings,
    mock_wallet: WalletManager,
    mock_llm: LLMInterface,
    mock_memory: AgentMemory,
    mock_scheduler: TaskScheduler,
) -> AtlasAgent:
    """Create a mock agent."""
    agent = AtlasAgent(
        settings=test_settings,
        wallet=mock_wallet,
        memory=mock_memory,
        scheduler=mock_scheduler,
        llm=mock_llm,
    )
    return agent


@pytest.fixture
def test_client(mock_agent: AtlasAgent) -> Generator[TestClient, None, None]:
    """Create a test client for the FastAPI app."""
    from src.api.routes.agent import set_agent
    from src.main import app

    set_agent(mock_agent)

    with TestClient(app) as client:
        yield client


@pytest.fixture
async def async_client(mock_agent: AtlasAgent) -> AsyncGenerator[AsyncClient, None]:
    """Create an async test client."""
    from src.api.routes.agent import set_agent
    from src.main import app

    set_agent(mock_agent)

    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client
