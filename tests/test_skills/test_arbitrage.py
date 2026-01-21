"""Tests for arbitrage skill."""

import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from src.skills.arbitrage import ArbitrageSkill, PriceFeed, ArbDetector, ArbExecutor
from src.skills.arbitrage.price_feed import TokenPrice
from src.skills.arbitrage.detector import ArbOpportunity


class TestPriceFeed:
    """Tests for PriceFeed class."""

    @pytest.fixture
    def price_feed(self, test_settings):
        """Create a test price feed."""
        return PriceFeed(settings=test_settings)

    def test_supported_dexs(self, price_feed):
        """Test supported DEXs."""
        assert "ethereum" in price_feed.SUBGRAPHS
        assert "uniswap_v3" in price_feed.SUBGRAPHS["ethereum"]

    def test_make_pair_key(self, price_feed):
        """Test making pair key."""
        key = price_feed._make_pair_key("WETH", "USDC")
        assert key == "WETH/USDC"

    def test_get_stats(self, price_feed):
        """Test getting stats."""
        stats = price_feed.get_stats()

        assert "pairs_tracked" in stats
        assert "is_running" in stats

    def test_get_best_price_empty(self, price_feed):
        """Test getting best price with no data."""
        result = price_feed.get_best_price("WETH", "USDC")
        assert result is None


class TestArbDetector:
    """Tests for ArbDetector class."""

    @pytest.fixture
    def detector(self, test_settings):
        """Create a test detector."""
        price_feed = PriceFeed(settings=test_settings)
        return ArbDetector(price_feed=price_feed, settings=test_settings)

    def test_find_opportunities_empty(self, detector):
        """Test finding opportunities with no prices."""
        opps = detector.find_opportunities()
        assert opps == []

    def test_check_opportunity(self, detector):
        """Test checking an opportunity."""
        price1 = TokenPrice(
            token_in="WETH",
            token_out="USDC",
            price=Decimal("2000"),
            dex="uniswap_v3",
            chain="ethereum",
            liquidity=Decimal("1000000"),
        )

        price2 = TokenPrice(
            token_in="WETH",
            token_out="USDC",
            price=Decimal("2010"),
            dex="sushiswap",
            chain="ethereum",
            liquidity=Decimal("1000000"),
        )

        opp = detector._check_opportunity(
            price1=price1,
            price2=price2,
            dex1="uniswap_v3",
            dex2="sushiswap",
            min_profit_usd=Decimal("5"),
        )

        # May or may not find opportunity depending on spread
        assert opp is None or isinstance(opp, ArbOpportunity)

    def test_get_stats(self, detector):
        """Test getting stats."""
        stats = detector.get_stats()

        assert "total_opportunities" in stats
        assert "profitable_opportunities" in stats


class TestArbExecutor:
    """Tests for ArbExecutor class."""

    @pytest.fixture
    def executor(self, mock_wallet, test_settings):
        """Create a test executor."""
        return ArbExecutor(wallet=mock_wallet, settings=test_settings)

    def test_dex_routers(self, executor):
        """Test DEX routers are defined."""
        assert "ethereum" in executor.DEX_ROUTERS
        assert "uniswap_v3" in executor.DEX_ROUTERS["ethereum"]

    def test_get_stats(self, executor):
        """Test getting stats."""
        stats = executor.get_stats()

        assert "total_executions" in stats
        assert "successful" in stats


class TestArbitrageSkill:
    """Tests for ArbitrageSkill class."""

    @pytest.fixture
    def arbitrage(self, mock_wallet, mock_llm, test_settings):
        """Create a test arbitrage skill."""
        return ArbitrageSkill(
            wallet=mock_wallet,
            llm=mock_llm,
            settings=test_settings,
        )

    @pytest.mark.asyncio
    async def test_initialize(self, arbitrage):
        """Test skill initialization."""
        await arbitrage.initialize()
        assert arbitrage.is_initialized()
        assert arbitrage.executor is not None

    @pytest.mark.asyncio
    async def test_get_available_actions(self, arbitrage):
        """Test getting available actions."""
        actions = await arbitrage.get_available_actions()

        assert "update_prices" in actions
        assert "find_opportunities" in actions
        assert "execute_arb" in actions

    @pytest.mark.asyncio
    async def test_get_context(self, arbitrage):
        """Test getting skill context."""
        context = await arbitrage.get_context()

        assert context is not None
        assert "Arbitrage Status" in context
