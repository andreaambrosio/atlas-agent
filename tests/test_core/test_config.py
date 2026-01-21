"""Tests for configuration module."""

import pytest

from src.config import Settings, get_settings


class TestSettings:
    """Tests for Settings class."""

    def test_default_settings(self):
        """Test default settings values."""
        settings = Settings()

        assert settings.api_host == "0.0.0.0"
        assert settings.api_port == 8000
        assert settings.agent_min_profit_usd == 10.0
        assert settings.agent_max_gas_gwei == 50
        assert settings.llm_provider == "openai"

    def test_get_chain_rpc(self):
        """Test getting RPC URL for a chain."""
        settings = Settings(
            ethereum_rpc_url="https://eth.test.com",
            base_rpc_url="https://base.test.com",
            arbitrum_rpc_url="https://arb.test.com",
        )

        assert settings.get_chain_rpc("ethereum") == "https://eth.test.com"
        assert settings.get_chain_rpc("base") == "https://base.test.com"
        assert settings.get_chain_rpc("arbitrum") == "https://arb.test.com"

    def test_get_chain_rpc_unknown(self):
        """Test getting RPC URL for unknown chain."""
        settings = Settings()

        with pytest.raises(ValueError, match="Unknown chain"):
            settings.get_chain_rpc("unknown_chain")

    def test_get_settings_cached(self):
        """Test that get_settings returns cached instance."""
        settings1 = get_settings()
        settings2 = get_settings()

        assert settings1 is settings2
