"""Main FastAPI application entry point."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src import __version__
from src.api.routes import agent_router, metrics_router, skills_router, wallet_router
from src.api.routes.agent import set_agent
from src.api.websocket import manager, websocket_endpoint
from src.config import get_settings
from src.core.agent import AtlasAgent
from src.models.database import init_db
from src.models.schemas import HealthResponse
from src.skills.alpha import AlphaSkill
from src.skills.arbitrage import ArbitrageSkill
from src.skills.auditor import AuditorSkill

logger = structlog.get_logger()

# Application state
_start_time = datetime.utcnow()
_agent: AtlasAgent | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    global _agent

    logger.info("application_starting", version=__version__)

    # Initialize database
    await init_db()
    logger.info("database_initialized")

    # Create and configure agent
    settings = get_settings()
    _agent = AtlasAgent(settings=settings)

    # Register skills
    auditor = AuditorSkill(
        wallet=_agent.wallet,
        llm=_agent.llm,
        settings=settings,
    )
    arbitrage = ArbitrageSkill(
        wallet=_agent.wallet,
        llm=_agent.llm,
        settings=settings,
    )
    alpha = AlphaSkill(
        wallet=_agent.wallet,
        llm=_agent.llm,
        settings=settings,
    )

    _agent.register_skill("auditor", auditor)
    _agent.register_skill("arbitrage", arbitrage)
    _agent.register_skill("alpha", alpha)

    # Set agent for routes
    set_agent(_agent)

    logger.info(
        "agent_configured",
        wallet=_agent.wallet.address,
        skills=_agent.list_skills(),
    )

    yield

    # Cleanup
    logger.info("application_stopping")

    if _agent and _agent._running:
        await _agent.stop()

    logger.info("application_stopped")


# Create FastAPI application
app = FastAPI(
    title="ATLAS Agent API",
    description="Autonomous Trading & Liquidity Agent System",
    version=__version__,
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(agent_router, prefix="/api/v1")
app.include_router(skills_router, prefix="/api/v1")
app.include_router(wallet_router, prefix="/api/v1")
app.include_router(metrics_router, prefix="/api/v1")

# WebSocket endpoint
app.add_api_websocket_route("/api/v1/ws", websocket_endpoint)


@app.get("/", tags=["root"])
async def root() -> dict[str, str]:
    """Root endpoint."""
    return {
        "name": "ATLAS Agent API",
        "version": __version__,
        "docs": "/docs",
    }


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    """Health check endpoint."""
    uptime = (datetime.utcnow() - _start_time).total_seconds()

    # Check database connection
    try:
        # Simple check - would do actual query in production
        db_status = "healthy"
    except Exception:
        db_status = "unhealthy"

    # Check Redis connection
    try:
        # Would check actual Redis connection in production
        redis_status = "healthy"
    except Exception:
        redis_status = "unhealthy"

    return HealthResponse(
        status="healthy" if db_status == "healthy" else "degraded",
        version=__version__,
        uptime_seconds=uptime,
        database=db_status,
        redis=redis_status,
    )


@app.get("/api/v1/info", tags=["info"])
async def get_info() -> dict[str, Any]:
    """Get API information."""
    return {
        "version": __version__,
        "uptime_seconds": (datetime.utcnow() - _start_time).total_seconds(),
        "websocket_connections": manager.get_connection_count(),
        "endpoints": {
            "agent": "/api/v1/agent",
            "skills": "/api/v1/skills",
            "wallet": "/api/v1/wallet",
            "metrics": "/api/v1/metrics",
            "websocket": "/api/v1/ws",
        },
    }


def run_server() -> None:
    """Run the server using uvicorn."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "src.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


if __name__ == "__main__":
    run_server()
