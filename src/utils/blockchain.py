"""Blockchain utility functions."""

import re
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


def is_valid_address(address: str) -> bool:
    """Check if a string is a valid Ethereum address."""
    if not address:
        return False

    # Check format
    if not re.match(r"^0x[a-fA-F0-9]{40}$", address):
        return False

    return True


def checksum_address(address: str) -> str:
    """Convert address to checksum format."""
    from web3 import Web3

    if not is_valid_address(address):
        raise ValueError(f"Invalid address: {address}")

    return Web3.to_checksum_address(address)


async def get_token_info(
    address: str,
    chain: str = "ethereum",
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """Get token information from Etherscan/explorer."""
    settings = settings or get_settings()

    api_urls = {
        "ethereum": "https://api.etherscan.io/api",
        "arbitrum": "https://api.arbiscan.io/api",
        "base": "https://api.basescan.org/api",
    }

    api_url = api_urls.get(chain)
    if not api_url:
        return None

    async with httpx.AsyncClient(timeout=30) as client:
        # Get token info
        params = {
            "module": "token",
            "action": "tokeninfo",
            "contractaddress": address,
            "apikey": settings.etherscan_api_key,
        }

        try:
            response = await client.get(api_url, params=params)
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "1" and data.get("result"):
                result = data["result"][0] if isinstance(data["result"], list) else data["result"]
                return {
                    "name": result.get("name"),
                    "symbol": result.get("symbol"),
                    "decimals": int(result.get("divisor", 18)),
                    "total_supply": result.get("totalSupply"),
                    "website": result.get("website"),
                }

        except Exception as e:
            logger.debug("get_token_info_error", address=address, error=str(e))

    return None


async def get_gas_price(
    chain: str = "ethereum",
    settings: Settings | None = None,
) -> dict[str, int] | None:
    """Get current gas prices."""
    settings = settings or get_settings()

    api_urls = {
        "ethereum": "https://api.etherscan.io/api",
        "arbitrum": "https://api.arbiscan.io/api",
        "base": "https://api.basescan.org/api",
    }

    api_url = api_urls.get(chain)
    if not api_url:
        return None

    async with httpx.AsyncClient(timeout=30) as client:
        params = {
            "module": "gastracker",
            "action": "gasoracle",
            "apikey": settings.etherscan_api_key,
        }

        try:
            response = await client.get(api_url, params=params)
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "1" and data.get("result"):
                result = data["result"]
                return {
                    "low": int(result.get("SafeGasPrice", 0)),
                    "average": int(result.get("ProposeGasPrice", 0)),
                    "high": int(result.get("FastGasPrice", 0)),
                }

        except Exception as e:
            logger.debug("get_gas_price_error", chain=chain, error=str(e))

    return None


def wei_to_eth(wei: int) -> float:
    """Convert wei to ETH."""
    return wei / 10**18


def eth_to_wei(eth: float) -> int:
    """Convert ETH to wei."""
    return int(eth * 10**18)


def gwei_to_wei(gwei: float) -> int:
    """Convert gwei to wei."""
    return int(gwei * 10**9)


def wei_to_gwei(wei: int) -> float:
    """Convert wei to gwei."""
    return wei / 10**9


def format_address(address: str, chars: int = 6) -> str:
    """Format address for display (0x1234...5678)."""
    if not address:
        return ""
    return f"{address[:chars+2]}...{address[-chars:]}"


def calculate_gas_cost_usd(
    gas_used: int,
    gas_price_gwei: float,
    eth_price_usd: float,
) -> float:
    """Calculate gas cost in USD."""
    gas_cost_eth = wei_to_eth(gas_used * gwei_to_wei(gas_price_gwei))
    return gas_cost_eth * eth_price_usd
