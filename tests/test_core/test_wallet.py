"""Tests for wallet module."""

import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, patch, MagicMock

from src.core.wallet import WalletManager, COMMON_TOKENS


class TestWalletManager:
    """Tests for WalletManager class."""

    def test_wallet_generation(self, test_settings):
        """Test wallet generation when no private key provided."""
        settings = test_settings
        settings.wallet_private_key = ""

        wallet = WalletManager(settings=settings)

        assert wallet.address.startswith("0x")
        assert len(wallet.address) == 42

    def test_wallet_from_private_key(self, test_settings):
        """Test wallet creation from private key."""
        private_key = "0x" + "a" * 64

        wallet = WalletManager(private_key=private_key, settings=test_settings)

        assert wallet.address.startswith("0x")
        assert len(wallet.address) == 42

    def test_wallet_address_property(self, mock_wallet):
        """Test address property."""
        assert mock_wallet.address.startswith("0x")
        assert len(mock_wallet.address) == 42

    def test_wallet_private_key_property(self, mock_wallet):
        """Test private key property."""
        pk = mock_wallet.private_key
        assert pk.startswith("0x") or len(pk) == 64

    @pytest.mark.asyncio
    async def test_get_balance(self, mock_wallet):
        """Test getting balance."""
        with patch.object(mock_wallet, "_get_web3") as mock_web3:
            mock_w3 = MagicMock()
            mock_w3.eth.get_balance = AsyncMock(return_value=1000000000000000000)
            mock_w3.from_wei = MagicMock(return_value=1.0)
            mock_web3.return_value = mock_w3

            balance = await mock_wallet.get_balance("ethereum")

            assert isinstance(balance, Decimal)

    def test_common_tokens(self):
        """Test common tokens are defined."""
        assert "ethereum" in COMMON_TOKENS
        assert "USDC" in COMMON_TOKENS["ethereum"]
        assert "WETH" in COMMON_TOKENS["ethereum"]

    def test_export_wallet_info(self, mock_wallet):
        """Test wallet info export."""
        info = mock_wallet.export_wallet_info()

        assert "address" in info
        assert "private_key" in info
        assert info["address"] == mock_wallet.address
