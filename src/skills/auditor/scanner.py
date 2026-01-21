"""Contract scanner for finding new contracts to audit."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


@dataclass
class Contract:
    """Represents a smart contract."""

    address: str
    chain: str
    name: str | None = None
    source_code: str | None = None
    bytecode: str | None = None
    verified: bool = False
    has_bounty: bool = False
    bounty_platform: str | None = None
    bounty_max_reward: float | None = None
    deployed_at: datetime | None = None
    deployer: str | None = None


class ContractScanner:
    """Scans for new contracts to audit."""

    ETHERSCAN_API_URLS = {
        "ethereum": "https://api.etherscan.io/api",
        "base": "https://api.basescan.org/api",
        "arbitrum": "https://api.arbiscan.io/api",
    }

    # Known bounty platforms and their contracts
    BOUNTY_PLATFORMS = {
        "immunefi": {
            "url": "https://immunefi.com",
            "min_reward": 1000,
        },
        "code4rena": {
            "url": "https://code4rena.com",
            "min_reward": 500,
        },
        "sherlock": {
            "url": "https://sherlock.xyz",
            "min_reward": 1000,
        },
    }

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._http_client = httpx.AsyncClient(timeout=30)
        self._scanned_addresses: set[str] = set()

    async def close(self) -> None:
        """Close HTTP client."""
        await self._http_client.aclose()

    async def fetch_new_contracts(
        self,
        chain: str = "ethereum",
        limit: int = 20,
    ) -> list[Contract]:
        """Fetch recently deployed contracts from Etherscan."""
        api_url = self.ETHERSCAN_API_URLS.get(chain)
        if not api_url:
            raise ValueError(f"Unsupported chain: {chain}")

        # Get recent verified contracts
        params = {
            "module": "contract",
            "action": "listcontracts",
            "page": 1,
            "offset": limit,
            "sort": "desc",
            "apikey": self.settings.etherscan_api_key,
        }

        try:
            response = await self._http_client.get(api_url, params=params)
            response.raise_for_status()
            data = response.json()

            if data.get("status") != "1":
                logger.warning("etherscan_api_error", message=data.get("message"))
                return []

            contracts = []
            for item in data.get("result", []):
                address = item.get("Address", item.get("ContractAddress", ""))
                if address and address not in self._scanned_addresses:
                    contract = Contract(
                        address=address,
                        chain=chain,
                        name=item.get("ContractName"),
                        verified=True,
                    )
                    contracts.append(contract)
                    self._scanned_addresses.add(address)

            logger.info("contracts_fetched", chain=chain, count=len(contracts))
            return contracts

        except Exception as e:
            logger.error("fetch_contracts_error", chain=chain, error=str(e))
            return []

    async def get_contract_source(
        self,
        address: str,
        chain: str = "ethereum",
    ) -> str | None:
        """Fetch verified source code for a contract."""
        api_url = self.ETHERSCAN_API_URLS.get(chain)
        if not api_url:
            return None

        params = {
            "module": "contract",
            "action": "getsourcecode",
            "address": address,
            "apikey": self.settings.etherscan_api_key,
        }

        try:
            response = await self._http_client.get(api_url, params=params)
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "1" and data.get("result"):
                result = data["result"][0]
                source_code = result.get("SourceCode", "")
                if source_code:
                    return source_code

            return None

        except Exception as e:
            logger.error("get_source_error", address=address, error=str(e))
            return None

    async def get_contract_bytecode(
        self,
        address: str,
        chain: str = "ethereum",
    ) -> str | None:
        """Fetch bytecode for a contract."""
        api_url = self.ETHERSCAN_API_URLS.get(chain)
        if not api_url:
            return None

        params = {
            "module": "proxy",
            "action": "eth_getCode",
            "address": address,
            "tag": "latest",
            "apikey": self.settings.etherscan_api_key,
        }

        try:
            response = await self._http_client.get(api_url, params=params)
            response.raise_for_status()
            data = response.json()

            return data.get("result")

        except Exception as e:
            logger.error("get_bytecode_error", address=address, error=str(e))
            return None

    async def check_bounty_eligibility(
        self,
        contract: Contract,
    ) -> Contract:
        """Check if a contract is part of any bug bounty program."""
        # In a real implementation, this would check Immunefi, Code4rena APIs
        # For now, we'll use a placeholder
        logger.debug("checking_bounty", address=contract.address)

        # Placeholder: In production, query bounty platform APIs
        # Example: Check if contract address is in active bounty scope

        return contract

    async def enrich_contract(self, contract: Contract) -> Contract:
        """Enrich a contract with source code and bounty info."""
        # Get source code
        source = await self.get_contract_source(contract.address, contract.chain)
        if source:
            contract.source_code = source
            contract.verified = True
        else:
            # Try to get bytecode for unverified contracts
            bytecode = await self.get_contract_bytecode(contract.address, contract.chain)
            contract.bytecode = bytecode

        # Check bounty eligibility
        contract = await self.check_bounty_eligibility(contract)

        return contract

    async def scan_new_contracts(
        self,
        chains: list[str] | None = None,
        limit_per_chain: int = 10,
    ) -> list[Contract]:
        """Scan multiple chains for new contracts."""
        if chains is None:
            chains = ["ethereum"]

        all_contracts = []
        for chain in chains:
            contracts = await self.fetch_new_contracts(chain, limit_per_chain)
            all_contracts.extend(contracts)

        logger.info("scan_complete", total_contracts=len(all_contracts))
        return all_contracts

    def get_stats(self) -> dict[str, Any]:
        """Get scanner statistics."""
        return {
            "scanned_addresses": len(self._scanned_addresses),
            "supported_chains": list(self.ETHERSCAN_API_URLS.keys()),
            "bounty_platforms": list(self.BOUNTY_PLATFORMS.keys()),
        }
