"""ATXP Integration - Payments Protocol for Agents.

ATLAS can both consume paid MCP tools and monetize its own capabilities
through the ATXP protocol.
"""

from src.atxp.client import ATXPClient, ATXPWallet
from src.atxp.server import ATXPServer, require_payment, PricingTier
from src.atxp.tools import PaidToolRegistry, PaidTool

__all__ = [
    "ATXPClient",
    "ATXPWallet",
    "ATXPServer",
    "require_payment",
    "PricingTier",
    "PaidToolRegistry",
    "PaidTool",
]
