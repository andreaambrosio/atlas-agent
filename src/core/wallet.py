"""Wallet management for ATLAS agent."""

from decimal import Decimal
from typing import Any

import structlog
from eth_account import Account
from eth_account.signers.local import LocalAccount
from web3 import AsyncWeb3
from web3.middleware import ExtraDataToPOAMiddleware
from web3.types import TxParams, TxReceipt

from src.config import Settings, get_settings

logger = structlog.get_logger()

# Common ERC20 ABI for balance and transfer
ERC20_ABI = [
    {
        "constant": True,
        "inputs": [{"name": "_owner", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"name": "balance", "type": "uint256"}],
        "type": "function",
    },
    {
        "constant": True,
        "inputs": [],
        "name": "decimals",
        "outputs": [{"name": "", "type": "uint8"}],
        "type": "function",
    },
    {
        "constant": True,
        "inputs": [],
        "name": "symbol",
        "outputs": [{"name": "", "type": "string"}],
        "type": "function",
    },
    {
        "constant": False,
        "inputs": [
            {"name": "_to", "type": "address"},
            {"name": "_value", "type": "uint256"},
        ],
        "name": "transfer",
        "outputs": [{"name": "", "type": "bool"}],
        "type": "function",
    },
    {
        "constant": False,
        "inputs": [
            {"name": "_spender", "type": "address"},
            {"name": "_value", "type": "uint256"},
        ],
        "name": "approve",
        "outputs": [{"name": "", "type": "bool"}],
        "type": "function",
    },
]

# Common token addresses by chain
COMMON_TOKENS: dict[str, dict[str, str]] = {
    "ethereum": {
        "USDC": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        "USDT": "0xdAC17F958D2ee523a2206206994597C13D831ec7",
        "WETH": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
        "DAI": "0x6B175474E89094C44Da98b954EesdeD39C2260E43d",
    },
    "base": {
        "USDC": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        "WETH": "0x4200000000000000000000000000000000000006",
    },
    "arbitrum": {
        "USDC": "0xaf88d065e77c8cC2239327C5EDb3A432268e5831",
        "USDT": "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9",
        "WETH": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
    },
}


class WalletManager:
    """Manages the agent's crypto wallet across multiple chains."""

    def __init__(
        self,
        private_key: str | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self._web3_instances: dict[str, AsyncWeb3] = {}

        # Generate or load wallet
        if private_key:
            self.account: LocalAccount = Account.from_key(private_key)
        elif self.settings.wallet_private_key:
            self.account = Account.from_key(self.settings.wallet_private_key)
        else:
            # Generate new wallet
            self.account = Account.create()
            logger.warning(
                "generated_new_wallet",
                address=self.account.address,
                message="Save the private key securely!",
            )

        logger.info("wallet_initialized", address=self.account.address)

    @property
    def address(self) -> str:
        """Get the wallet address."""
        return self.account.address

    @property
    def private_key(self) -> str:
        """Get the private key (handle with care!)."""
        return self.account.key.hex()

    def _get_web3(self, chain: str) -> AsyncWeb3:
        """Get or create Web3 instance for a chain."""
        if chain not in self._web3_instances:
            rpc_url = self.settings.get_chain_rpc(chain)
            w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(rpc_url))
            # Add POA middleware for chains like Base and Arbitrum
            if chain in ("base", "arbitrum"):
                w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
            self._web3_instances[chain] = w3
        return self._web3_instances[chain]

    async def get_balance(self, chain: str = "ethereum") -> Decimal:
        """Get native token balance in ETH."""
        w3 = self._get_web3(chain)
        balance_wei = await w3.eth.get_balance(self.address)
        balance_eth = w3.from_wei(balance_wei, "ether")
        logger.debug("balance_check", chain=chain, balance=str(balance_eth))
        return Decimal(str(balance_eth))

    async def get_token_balance(
        self,
        token: str,
        chain: str = "ethereum",
    ) -> Decimal:
        """Get ERC20 token balance."""
        w3 = self._get_web3(chain)

        # Resolve token symbol to address if needed
        if not token.startswith("0x"):
            token_address = COMMON_TOKENS.get(chain, {}).get(token.upper())
            if not token_address:
                raise ValueError(f"Unknown token {token} on {chain}")
        else:
            token_address = token

        contract = w3.eth.contract(
            address=w3.to_checksum_address(token_address),
            abi=ERC20_ABI,
        )

        balance = await contract.functions.balanceOf(self.address).call()
        decimals = await contract.functions.decimals().call()

        return Decimal(str(balance)) / Decimal(10**decimals)

    async def get_all_balances(self, chain: str = "ethereum") -> dict[str, Decimal]:
        """Get all relevant balances for a chain."""
        balances = {"ETH": await self.get_balance(chain)}

        for token in COMMON_TOKENS.get(chain, {}):
            try:
                balances[token] = await self.get_token_balance(token, chain)
            except Exception as e:
                logger.warning("token_balance_error", token=token, error=str(e))

        return balances

    async def send_transaction(
        self,
        to: str,
        value: int = 0,
        data: bytes = b"",
        chain: str = "ethereum",
        gas_limit: int | None = None,
        max_fee_per_gas: int | None = None,
        max_priority_fee_per_gas: int | None = None,
    ) -> TxReceipt:
        """Sign and send a transaction."""
        w3 = self._get_web3(chain)

        # Build transaction
        nonce = await w3.eth.get_transaction_count(self.address)
        chain_id = await w3.eth.chain_id

        tx: TxParams = {
            "from": self.address,
            "to": w3.to_checksum_address(to),
            "value": value,
            "nonce": nonce,
            "chainId": chain_id,
        }

        if data:
            tx["data"] = data

        # Estimate gas if not provided
        if gas_limit is None:
            gas_limit = await w3.eth.estimate_gas(tx)
        tx["gas"] = int(gas_limit * 1.2)  # 20% buffer

        # Get gas prices if not provided
        if max_fee_per_gas is None or max_priority_fee_per_gas is None:
            latest_block = await w3.eth.get_block("latest")
            base_fee = latest_block.get("baseFeePerGas", 0)
            priority_fee = await w3.eth.max_priority_fee

            if max_priority_fee_per_gas is None:
                max_priority_fee_per_gas = priority_fee
            if max_fee_per_gas is None:
                max_fee_per_gas = base_fee * 2 + max_priority_fee_per_gas

        tx["maxFeePerGas"] = max_fee_per_gas
        tx["maxPriorityFeePerGas"] = max_priority_fee_per_gas

        # Sign and send
        signed_tx = self.account.sign_transaction(tx)
        tx_hash = await w3.eth.send_raw_transaction(signed_tx.raw_transaction)

        logger.info("transaction_sent", tx_hash=tx_hash.hex(), chain=chain)

        # Wait for receipt
        receipt = await w3.eth.wait_for_transaction_receipt(tx_hash)

        if receipt["status"] == 0:
            logger.error("transaction_failed", tx_hash=tx_hash.hex())
            raise RuntimeError(f"Transaction failed: {tx_hash.hex()}")

        logger.info(
            "transaction_confirmed",
            tx_hash=tx_hash.hex(),
            gas_used=receipt["gasUsed"],
        )

        return receipt

    async def send_eth(
        self,
        to: str,
        amount: Decimal,
        chain: str = "ethereum",
    ) -> TxReceipt:
        """Send native ETH to an address."""
        w3 = self._get_web3(chain)
        value = w3.to_wei(amount, "ether")
        return await self.send_transaction(to=to, value=value, chain=chain)

    async def send_token(
        self,
        token: str,
        to: str,
        amount: Decimal,
        chain: str = "ethereum",
    ) -> TxReceipt:
        """Send ERC20 tokens to an address."""
        w3 = self._get_web3(chain)

        # Resolve token address
        if not token.startswith("0x"):
            token_address = COMMON_TOKENS.get(chain, {}).get(token.upper())
            if not token_address:
                raise ValueError(f"Unknown token {token} on {chain}")
        else:
            token_address = token

        contract = w3.eth.contract(
            address=w3.to_checksum_address(token_address),
            abi=ERC20_ABI,
        )

        decimals = await contract.functions.decimals().call()
        amount_wei = int(amount * Decimal(10**decimals))

        # Build transfer call data
        transfer_data = contract.encode_abi("transfer", [to, amount_wei])

        return await self.send_transaction(
            to=token_address,
            data=transfer_data,
            chain=chain,
        )

    async def approve_token(
        self,
        token: str,
        spender: str,
        amount: Decimal | None = None,
        chain: str = "ethereum",
    ) -> TxReceipt:
        """Approve a spender to use tokens."""
        w3 = self._get_web3(chain)

        # Resolve token address
        if not token.startswith("0x"):
            token_address = COMMON_TOKENS.get(chain, {}).get(token.upper())
            if not token_address:
                raise ValueError(f"Unknown token {token} on {chain}")
        else:
            token_address = token

        contract = w3.eth.contract(
            address=w3.to_checksum_address(token_address),
            abi=ERC20_ABI,
        )

        if amount is None:
            # Max approval
            amount_wei = 2**256 - 1
        else:
            decimals = await contract.functions.decimals().call()
            amount_wei = int(amount * Decimal(10**decimals))

        approve_data = contract.encode_abi("approve", [spender, amount_wei])

        return await self.send_transaction(
            to=token_address,
            data=approve_data,
            chain=chain,
        )

    async def swap(
        self,
        from_token: str,
        to_token: str,
        amount: Decimal,
        chain: str = "ethereum",
        slippage: float = 0.5,
    ) -> TxReceipt:
        """Execute a token swap via DEX aggregator.

        This is a placeholder that would integrate with 1inch or 0x API.
        """
        # TODO: Implement actual DEX integration
        logger.info(
            "swap_requested",
            from_token=from_token,
            to_token=to_token,
            amount=str(amount),
            chain=chain,
            slippage=slippage,
        )
        raise NotImplementedError("DEX swap integration not yet implemented")

    def export_wallet_info(self) -> dict[str, Any]:
        """Export wallet information (for backup purposes)."""
        return {
            "address": self.address,
            "private_key": self.private_key,  # Handle with extreme care!
        }
