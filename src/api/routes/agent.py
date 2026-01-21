"""Agent control endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.core.agent import AgentStatus, AtlasAgent
from src.models.schemas import AgentStatusResponse

router = APIRouter(prefix="/agent", tags=["agent"])

# Global agent instance (will be set by main.py)
_agent: AtlasAgent | None = None


def get_agent() -> AtlasAgent:
    """Get the agent instance."""
    if _agent is None:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    return _agent


def set_agent(agent: AtlasAgent) -> None:
    """Set the global agent instance."""
    global _agent
    _agent = agent


@router.get("/status", response_model=AgentStatusResponse)
async def get_status(agent: AtlasAgent = Depends(get_agent)) -> AgentStatusResponse:
    """Get current agent status."""
    status = agent.get_status()
    return AgentStatusResponse(**status)


@router.post("/start")
async def start_agent(agent: AtlasAgent = Depends(get_agent)) -> dict[str, Any]:
    """Start the agent."""
    if agent.status == AgentStatus.RUNNING:
        raise HTTPException(status_code=400, detail="Agent is already running")

    await agent.start()
    return {"status": "started", "message": "Agent started successfully"}


@router.post("/stop")
async def stop_agent(agent: AtlasAgent = Depends(get_agent)) -> dict[str, Any]:
    """Stop the agent."""
    if agent.status == AgentStatus.STOPPED:
        raise HTTPException(status_code=400, detail="Agent is already stopped")

    await agent.stop()
    return {"status": "stopped", "message": "Agent stopped successfully"}


@router.post("/pause")
async def pause_agent(agent: AtlasAgent = Depends(get_agent)) -> dict[str, Any]:
    """Pause the agent."""
    if agent.status != AgentStatus.RUNNING:
        raise HTTPException(status_code=400, detail="Agent is not running")

    await agent.pause()
    return {"status": "paused", "message": "Agent paused successfully"}


@router.post("/resume")
async def resume_agent(agent: AtlasAgent = Depends(get_agent)) -> dict[str, Any]:
    """Resume the agent from paused state."""
    if agent.status != AgentStatus.PAUSED:
        raise HTTPException(status_code=400, detail="Agent is not paused")

    await agent.resume()
    return {"status": "running", "message": "Agent resumed successfully"}


@router.get("/actions")
async def get_actions(
    limit: int = 50,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Get recent agent actions."""
    actions = agent._action_history[-limit:]
    return {
        "count": len(actions),
        "actions": [
            {
                "skill": a.skill,
                "action_type": a.action_type,
                "success": a.success,
                "profit": float(a.profit) if a.profit else None,
                "error": a.error,
                "created_at": a.created_at.isoformat(),
            }
            for a in actions
        ],
    }
