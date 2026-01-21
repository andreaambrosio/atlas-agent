"""Tests for alpha skill."""

import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from src.skills.alpha import AlphaSkill, WhaleMonitor, SignalGenerator, AlphaPublisher
from src.skills.alpha.monitors import WhaleMove, MoveType
from src.skills.alpha.signals import Signal, SignalType, SignalConfidence, TimeHorizon
from src.skills.alpha.publisher import PublishChannel, Publication, PublishStatus


class TestWhaleMonitor:
    """Tests for WhaleMonitor class."""

    @pytest.fixture
    def monitor(self, test_settings):
        """Create a test monitor."""
        return WhaleMonitor(settings=test_settings)

    def test_known_whales(self, monitor):
        """Test known whales are defined."""
        assert len(monitor.KNOWN_WHALES) > 0

    def test_min_track_usd(self, monitor):
        """Test minimum track threshold."""
        assert monitor.MIN_TRACK_USD == Decimal("50000")

    def test_get_stats(self, monitor):
        """Test getting stats."""
        stats = monitor.get_stats()

        assert "total_moves" in stats
        assert "monitoring" in stats


class TestSignalGenerator:
    """Tests for SignalGenerator class."""

    @pytest.fixture
    def generator(self, mock_llm, test_settings):
        """Create a test generator."""
        return SignalGenerator(llm=mock_llm, settings=test_settings)

    def test_generate_signal_id(self, generator):
        """Test generating signal ID."""
        id1 = generator._generate_signal_id()
        id2 = generator._generate_signal_id()

        assert id1 != id2
        assert id1.startswith("sig_")

    def test_filter_signals(self, generator):
        """Test filtering signals."""
        # Add some test signals
        generator._signals = [
            Signal(
                id="1",
                signal_type=SignalType.BUY,
                token="ETH",
                chain="ethereum",
                confidence=SignalConfidence.HIGH,
                time_horizon=TimeHorizon.SHORT,
                reasoning="Test",
                source_data={},
                published=False,
            ),
            Signal(
                id="2",
                signal_type=SignalType.SELL,
                token="BTC",
                chain="ethereum",
                confidence=SignalConfidence.LOW,
                time_horizon=TimeHorizon.MEDIUM,
                reasoning="Test",
                source_data={},
                published=True,
            ),
        ]

        # Filter by type
        buy_signals = generator.filter_signals(signal_type=SignalType.BUY)
        assert len(buy_signals) == 1

        # Filter by published
        unpublished = generator.filter_signals(published=False)
        assert len(unpublished) == 1

    def test_get_stats(self, generator):
        """Test getting stats."""
        stats = generator.get_stats()

        assert "total_signals" in stats
        assert "published" in stats


class TestAlphaPublisher:
    """Tests for AlphaPublisher class."""

    @pytest.fixture
    def publisher(self, test_settings):
        """Create a test publisher."""
        return AlphaPublisher(settings=test_settings)

    def test_available_channels(self, publisher):
        """Test detecting available channels."""
        channels = publisher.get_available_channels()

        assert "console" in channels  # Always available

    @pytest.mark.asyncio
    async def test_publish_console(self, publisher):
        """Test publishing to console."""
        result = await publisher._publish_console("Test message")

        assert result["success"] is True
        assert result["id"] == "console"

    def test_get_stats(self, publisher):
        """Test getting stats."""
        stats = publisher.get_stats()

        assert "total_publications" in stats
        assert "available_channels" in stats


class TestSignal:
    """Tests for Signal class."""

    def test_signal_creation(self):
        """Test creating a signal."""
        signal = Signal(
            id="test_1",
            signal_type=SignalType.BUY,
            token="ETH",
            chain="ethereum",
            confidence=SignalConfidence.HIGH,
            time_horizon=TimeHorizon.SHORT,
            reasoning="Strong buy signal",
            source_data={"whale": "0x123"},
        )

        assert signal.id == "test_1"
        assert signal.signal_type == SignalType.BUY
        assert signal.published is False

    def test_to_message(self):
        """Test formatting signal as message."""
        signal = Signal(
            id="test_1",
            signal_type=SignalType.BUY,
            token="ETH",
            chain="ethereum",
            confidence=SignalConfidence.HIGH,
            time_horizon=TimeHorizon.SHORT,
            reasoning="Strong buy signal",
            source_data={},
        )

        message = signal.to_message()

        assert "BUY" in message
        assert "ETH" in message
        assert "Strong buy signal" in message


class TestAlphaSkill:
    """Tests for AlphaSkill class."""

    @pytest.fixture
    def alpha(self, mock_wallet, mock_llm, test_settings):
        """Create a test alpha skill."""
        return AlphaSkill(
            wallet=mock_wallet,
            llm=mock_llm,
            settings=test_settings,
        )

    @pytest.mark.asyncio
    async def test_initialize(self, alpha):
        """Test skill initialization."""
        await alpha.initialize()
        assert alpha.is_initialized()

    @pytest.mark.asyncio
    async def test_get_available_actions(self, alpha):
        """Test getting available actions."""
        actions = await alpha.get_available_actions()

        assert "monitor_whales" in actions
        assert "generate_signal" in actions
        assert "publish" in actions

    @pytest.mark.asyncio
    async def test_get_context(self, alpha):
        """Test getting skill context."""
        context = await alpha.get_context()

        assert context is not None
        assert "Alpha Status" in context
