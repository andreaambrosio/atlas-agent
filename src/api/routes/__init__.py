"""API routes for ATLAS agent."""

from src.api.routes.agent import router as agent_router
from src.api.routes.metrics import router as metrics_router
from src.api.routes.skills import router as skills_router
from src.api.routes.wallet import router as wallet_router

__all__ = [
    "agent_router",
    "skills_router",
    "wallet_router",
    "metrics_router",
]
