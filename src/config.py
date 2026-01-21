"""Configuration management for ATLAS agent."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default="sqlite+aiosqlite:///./atlas.db",
        description="Database connection URL (SQLite for dev, PostgreSQL for prod)",
    )
    redis_url: str = Field(
        default="redis://localhost:6379",
        description="Redis connection URL",
    )

    # Blockchain RPCs
    ethereum_rpc_url: str = Field(
        default="https://eth-mainnet.g.alchemy.com/v2/demo",
        description="Ethereum mainnet RPC URL",
    )
    base_rpc_url: str = Field(
        default="https://mainnet.base.org",
        description="Base mainnet RPC URL",
    )
    arbitrum_rpc_url: str = Field(
        default="https://arb1.arbitrum.io/rpc",
        description="Arbitrum One RPC URL",
    )

    # API Keys
    etherscan_api_key: str = Field(default="", description="Etherscan API key")
    openai_api_key: str = Field(default="", description="OpenAI API key")
    anthropic_api_key: str = Field(default="", description="Anthropic API key")
    alchemy_api_key: str = Field(default="", description="Alchemy API key")

    # Wallet
    wallet_private_key: str = Field(
        default="",
        description="Wallet private key (leave empty to generate new)",
    )

    # Telegram
    telegram_bot_token: str = Field(default="", description="Telegram bot token")
    telegram_channel_id: str = Field(default="", description="Telegram channel ID")

    # Twitter
    twitter_api_key: str = Field(default="", description="Twitter API key")
    twitter_api_secret: str = Field(default="", description="Twitter API secret")
    twitter_access_token: str = Field(default="", description="Twitter access token")
    twitter_access_secret: str = Field(default="", description="Twitter access secret")

    # Flashbots
    flashbots_signing_key: str = Field(default="", description="Flashbots signing key")

    # Agent Configuration
    agent_min_profit_usd: float = Field(
        default=10.0,
        description="Minimum profit in USD to execute a trade",
    )
    agent_max_gas_gwei: int = Field(
        default=50,
        description="Maximum gas price in Gwei",
    )
    agent_check_interval_seconds: int = Field(
        default=30,
        description="Interval between agent checks",
    )

    # LLM Configuration
    llm_provider: Literal["openai", "anthropic"] = Field(
        default="openai",
        description="LLM provider to use",
    )
    llm_model: str = Field(
        default="gpt-4-turbo-preview",
        description="LLM model name",
    )

    # API Server
    api_host: str = Field(default="0.0.0.0", description="API host")
    api_port: int = Field(default=8000, description="API port")

    # Simulation Mode
    simulation_mode: bool = Field(
        default=False,
        description="Run in simulation mode with fake data",
    )

    def get_chain_rpc(self, chain: str) -> str:
        """Get RPC URL for a specific chain."""
        chain_rpcs = {
            "ethereum": self.ethereum_rpc_url,
            "base": self.base_rpc_url,
            "arbitrum": self.arbitrum_rpc_url,
        }
        if chain not in chain_rpcs:
            raise ValueError(f"Unknown chain: {chain}")
        return chain_rpcs[chain]


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
