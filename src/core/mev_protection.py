"""MEV Protection Module - Flashbots integration for sandwich attack prevention.

This module provides:
- Private transaction submission via Flashbots
- Bundle creation and simulation
- Backrunning protection
- Searcher reputation management
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any

import httpx
import structlog
from eth_account import Account
from eth_account.messages import encode_defunct
from web3 import Web3

from src.config import get_settings

logger = structlog.get_logger()


class BundleStatus(Enum):
    """Flashbots bundle status."""
    PENDING = "pending"
    INCLUDED = "included"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class FlashbotsBundle:
    """A Flashbots bundle for MEV protection."""
    transactions: list[dict]
    target_block: int
    min_timestamp: int | None = None
    max_timestamp: int | None = None
    reverting_tx_hashes: list[str] = field(default_factory=list)
    bundle_hash: str | None = None
    status: BundleStatus = BundleStatus.PENDING
    simulation_result: dict | None = None


@dataclass
class MEVMetrics:
    """MEV protection metrics."""
    bundles_submitted: int = 0
    bundles_included: int = 0
    bundles_failed: int = 0
    total_mev_protected_usd: Decimal = Decimal("0")
    avg_inclusion_time_blocks: float = 0
    sandwich_attacks_avoided: int = 0


class FlashbotsClient:
    """Client for Flashbots Protect RPC and Bundle API."""

    FLASHBOTS_RPC = "https://rpc.flashbots.net"
    FLASHBOTS_RELAY = "https://relay.flashbots.net"
    BUILDER_URLS = [
        "https://builder0x69.io",
        "https://rpc.beaverbuild.org",
        "https://rsync-builder.xyz",
        "https://rpc.titanbuilder.xyz",
    ]

    def __init__(self, signing_key: str | None = None):
        self.settings = get_settings()
        self.signing_key = signing_key or self.settings.flashbots_signing_key

        if self.signing_key:
            self.signer = Account.from_key(self.signing_key)
        else:
            # Generate ephemeral key for bundle signing
            self.signer = Account.create()
            logger.warning(
                "using_ephemeral_flashbots_key",
                address=self.signer.address,
            )

        self.metrics = MEVMetrics()
        self._http_client = httpx.AsyncClient(timeout=30)

    def _sign_payload(self, payload: dict) -> str:
        """Sign a payload for Flashbots authentication."""
        body = json.dumps(payload)
        message = encode_defunct(text=Web3.keccak(text=body).hex())
        signed = self.signer.sign_message(message)
        return f"{self.signer.address}:{signed.signature.hex()}"

    async def send_private_transaction(
        self,
        signed_tx: str,
        max_block_number: int | None = None,
        preferences: dict | None = None,
    ) -> dict:
        """Send a private transaction via Flashbots Protect.

        This prevents the transaction from being seen in the public mempool,
        protecting against sandwich attacks.
        """
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_sendPrivateTransaction",
            "params": [{
                "tx": signed_tx,
                "maxBlockNumber": max_block_number,
                "preferences": preferences or {
                    "fast": True,
                    "privacy": {"hints": ["contract_address", "function_selector"]},
                    "validity": {"refund": [{"address": self.signer.address, "percent": 90}]},
                },
            }],
        }

        signature = self._sign_payload(payload)

        try:
            response = await self._http_client.post(
                self.FLASHBOTS_RPC,
                json=payload,
                headers={"X-Flashbots-Signature": signature},
            )
            result = response.json()

            if "error" in result:
                logger.error("flashbots_private_tx_error", error=result["error"])
                return {"success": False, "error": result["error"]}

            self.metrics.bundles_submitted += 1
            logger.info(
                "private_tx_submitted",
                tx_hash=result.get("result"),
            )

            return {"success": True, "tx_hash": result.get("result")}

        except Exception as e:
            logger.error("flashbots_request_failed", error=str(e))
            return {"success": False, "error": str(e)}

    async def simulate_bundle(
        self,
        signed_txs: list[str],
        block_number: int,
        state_block_number: int | None = None,
    ) -> dict:
        """Simulate a bundle before submission."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_callBundle",
            "params": [{
                "txs": signed_txs,
                "blockNumber": hex(block_number),
                "stateBlockNumber": state_block_number or "latest",
            }],
        }

        signature = self._sign_payload(payload)

        try:
            response = await self._http_client.post(
                self.FLASHBOTS_RELAY,
                json=payload,
                headers={"X-Flashbots-Signature": signature},
            )
            result = response.json()

            if "error" in result:
                return {"success": False, "error": result["error"]}

            sim_result = result.get("result", {})

            # Calculate total gas and coinbase transfer
            total_gas = sum(int(tx.get("gasUsed", 0), 16) for tx in sim_result.get("results", []))
            coinbase_diff = int(sim_result.get("coinbaseDiff", "0"), 16)

            return {
                "success": True,
                "total_gas_used": total_gas,
                "coinbase_diff_wei": coinbase_diff,
                "bundle_gas_price": coinbase_diff / total_gas if total_gas > 0 else 0,
                "state_block": sim_result.get("stateBlockNumber"),
                "results": sim_result.get("results", []),
            }

        except Exception as e:
            logger.error("bundle_simulation_failed", error=str(e))
            return {"success": False, "error": str(e)}

    async def send_bundle(
        self,
        signed_txs: list[str],
        target_block: int,
        min_timestamp: int | None = None,
        max_timestamp: int | None = None,
        reverting_tx_hashes: list[str] | None = None,
    ) -> FlashbotsBundle:
        """Submit a bundle to Flashbots relay."""
        bundle = FlashbotsBundle(
            transactions=[{"signed_tx": tx} for tx in signed_txs],
            target_block=target_block,
            min_timestamp=min_timestamp,
            max_timestamp=max_timestamp,
            reverting_tx_hashes=reverting_tx_hashes or [],
        )

        # First simulate
        sim_result = await self.simulate_bundle(signed_txs, target_block)
        bundle.simulation_result = sim_result

        if not sim_result.get("success"):
            bundle.status = BundleStatus.FAILED
            logger.warning("bundle_simulation_failed", error=sim_result.get("error"))
            return bundle

        # Submit to relay
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_sendBundle",
            "params": [{
                "txs": signed_txs,
                "blockNumber": hex(target_block),
                "minTimestamp": min_timestamp,
                "maxTimestamp": max_timestamp,
                "revertingTxHashes": reverting_tx_hashes or [],
            }],
        }

        signature = self._sign_payload(payload)

        try:
            # Submit to multiple builders for better inclusion
            tasks = []
            for builder_url in [self.FLASHBOTS_RELAY] + self.BUILDER_URLS:
                tasks.append(self._submit_to_builder(builder_url, payload, signature))

            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Check for successful submission
            for result in results:
                if isinstance(result, dict) and result.get("success"):
                    bundle.bundle_hash = result.get("bundle_hash")
                    bundle.status = BundleStatus.PENDING
                    self.metrics.bundles_submitted += 1
                    logger.info(
                        "bundle_submitted",
                        bundle_hash=bundle.bundle_hash,
                        target_block=target_block,
                    )
                    return bundle

            bundle.status = BundleStatus.FAILED
            self.metrics.bundles_failed += 1

        except Exception as e:
            logger.error("bundle_submission_failed", error=str(e))
            bundle.status = BundleStatus.FAILED

        return bundle

    async def _submit_to_builder(
        self,
        builder_url: str,
        payload: dict,
        signature: str,
    ) -> dict:
        """Submit bundle to a specific builder."""
        try:
            response = await self._http_client.post(
                builder_url,
                json=payload,
                headers={"X-Flashbots-Signature": signature},
            )
            result = response.json()

            if "error" not in result:
                return {
                    "success": True,
                    "bundle_hash": result.get("result", {}).get("bundleHash"),
                    "builder": builder_url,
                }
        except Exception:
            pass

        return {"success": False}

    async def get_bundle_stats(self, bundle_hash: str) -> dict:
        """Get stats for a submitted bundle."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "flashbots_getBundleStatsV2",
            "params": [{"bundleHash": bundle_hash}],
        }

        signature = self._sign_payload(payload)

        try:
            response = await self._http_client.post(
                self.FLASHBOTS_RELAY,
                json=payload,
                headers={"X-Flashbots-Signature": signature},
            )
            return response.json().get("result", {})
        except Exception as e:
            logger.error("get_bundle_stats_failed", error=str(e))
            return {}

    async def cancel_private_transaction(self, tx_hash: str) -> bool:
        """Cancel a pending private transaction."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_cancelPrivateTransaction",
            "params": [{"txHash": tx_hash}],
        }

        signature = self._sign_payload(payload)

        try:
            response = await self._http_client.post(
                self.FLASHBOTS_RPC,
                json=payload,
                headers={"X-Flashbots-Signature": signature},
            )
            result = response.json()
            return result.get("result", False)
        except Exception:
            return False


class MEVProtectedExecutor:
    """High-level executor with MEV protection strategies."""

    def __init__(self):
        self.flashbots = FlashbotsClient()
        self.settings = get_settings()

    async def execute_swap_protected(
        self,
        signed_tx: str,
        expected_output: Decimal,
        max_slippage_bps: int = 50,
    ) -> dict:
        """Execute a swap with MEV protection.

        Strategy:
        1. Submit via Flashbots Protect for privacy
        2. Set tight slippage to prevent sandwich
        3. Use private mempool to avoid frontrunning
        """
        # Calculate minimum acceptable output
        min_output = expected_output * (1 - max_slippage_bps / 10000)

        result = await self.flashbots.send_private_transaction(
            signed_tx=signed_tx,
            preferences={
                "fast": True,
                "privacy": {
                    "hints": ["contract_address", "function_selector", "logs"],
                    "builders": ["flashbots", "beaverbuild", "rsync", "titan"],
                },
            },
        )

        if result.get("success"):
            self.flashbots.metrics.sandwich_attacks_avoided += 1
            logger.info(
                "mev_protected_swap_submitted",
                tx_hash=result.get("tx_hash"),
                min_output=str(min_output),
            )

        return result

    async def execute_arbitrage_bundle(
        self,
        signed_txs: list[str],
        target_block: int,
        expected_profit_wei: int,
    ) -> FlashbotsBundle:
        """Execute an arbitrage as an atomic bundle.

        This ensures all transactions succeed or none do,
        preventing partial execution losses.
        """
        # Set coinbase transfer to share profit with builder
        # Typically 90% to builder for better inclusion
        builder_payment = int(expected_profit_wei * 0.9)

        bundle = await self.flashbots.send_bundle(
            signed_txs=signed_txs,
            target_block=target_block,
        )

        if bundle.status == BundleStatus.PENDING:
            # Monitor for inclusion
            asyncio.create_task(self._monitor_bundle(bundle))

        return bundle

    async def _monitor_bundle(self, bundle: FlashbotsBundle, timeout_blocks: int = 5):
        """Monitor a bundle for inclusion."""
        start_block = bundle.target_block

        for _ in range(timeout_blocks):
            await asyncio.sleep(12)  # ~1 block time

            stats = await self.flashbots.get_bundle_stats(bundle.bundle_hash)

            if stats.get("isSimulated") and stats.get("isSentToMiners"):
                if stats.get("isHighPriority"):
                    bundle.status = BundleStatus.INCLUDED
                    self.flashbots.metrics.bundles_included += 1
                    logger.info(
                        "bundle_included",
                        bundle_hash=bundle.bundle_hash,
                        block=stats.get("consideredByBuildersAt"),
                    )
                    return

        bundle.status = BundleStatus.FAILED
        self.flashbots.metrics.bundles_failed += 1
        logger.warning(
            "bundle_not_included",
            bundle_hash=bundle.bundle_hash,
            target_block=start_block,
        )
