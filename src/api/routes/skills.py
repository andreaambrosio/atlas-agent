"""Skills management endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.api.routes.agent import get_agent
from src.core.agent import AtlasAgent
from src.models.schemas import SkillExecuteRequest, SkillExecuteResponse, SkillStatusResponse

router = APIRouter(prefix="/skills", tags=["skills"])


@router.get("")
async def list_skills(agent: AtlasAgent = Depends(get_agent)) -> dict[str, Any]:
    """List all registered skills."""
    skills = []
    for name in agent.list_skills():
        skill = agent.get_skill(name)
        if skill:
            skills.append({
                "name": skill.name,
                "description": skill.description,
                "initialized": skill.is_initialized(),
            })

    return {"skills": skills, "count": len(skills)}


@router.get("/{skill_name}", response_model=SkillStatusResponse)
async def get_skill_status(
    skill_name: str,
    agent: AtlasAgent = Depends(get_agent),
) -> SkillStatusResponse:
    """Get status of a specific skill."""
    skill = agent.get_skill(skill_name)
    if not skill:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    context = await skill.get_context() if hasattr(skill, "get_context") else None

    return SkillStatusResponse(
        name=skill.name,
        description=skill.description,
        initialized=skill.is_initialized(),
        context=context,
    )


@router.get("/{skill_name}/actions")
async def get_skill_actions(
    skill_name: str,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Get available actions for a skill."""
    skill = agent.get_skill(skill_name)
    if not skill:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    actions = await skill.get_available_actions()

    return {
        "skill": skill_name,
        "actions": actions,
    }


@router.post("/{skill_name}/execute", response_model=SkillExecuteResponse)
async def execute_skill(
    skill_name: str,
    request: SkillExecuteRequest,
    agent: AtlasAgent = Depends(get_agent),
) -> SkillExecuteResponse:
    """Execute a skill action manually."""
    skill = agent.get_skill(skill_name)
    if not skill:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    # Check if action exists
    available_actions = await skill.get_available_actions()
    if request.action not in available_actions:
        raise HTTPException(
            status_code=400,
            detail=f"Action '{request.action}' not available. Available: {available_actions}",
        )

    # Execute the action
    result = await agent.execute_skill(
        skill_name=skill_name,
        action_type=request.action,
        params=request.params,
    )

    return SkillExecuteResponse(
        success=result.success,
        skill=skill_name,
        action=request.action,
        result=result.result,
        error=result.error,
    )


# Skill-specific convenience endpoints

@router.post("/auditor/scan")
async def scan_contracts(
    chains: list[str] | None = None,
    limit: int = 10,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Scan for new contracts to audit."""
    skill = agent.get_skill("auditor")
    if not skill:
        raise HTTPException(status_code=404, detail="Auditor skill not registered")

    return await skill.scan_new_contracts(chains=chains, limit=limit)


@router.post("/auditor/analyze")
async def analyze_contract(
    address: str | None = None,
    chain: str = "ethereum",
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Analyze a contract for vulnerabilities."""
    skill = agent.get_skill("auditor")
    if not skill:
        raise HTTPException(status_code=404, detail="Auditor skill not registered")

    return await skill.analyze_contract(address=address, chain=chain)


@router.post("/arbitrage/prices")
async def update_prices(
    chains: list[str] | None = None,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Update DEX prices."""
    skill = agent.get_skill("arbitrage")
    if not skill:
        raise HTTPException(status_code=404, detail="Arbitrage skill not registered")

    return await skill.update_prices(chains=chains)


@router.get("/arbitrage/opportunities")
async def get_opportunities(
    min_profit_usd: float | None = None,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Find arbitrage opportunities."""
    skill = agent.get_skill("arbitrage")
    if not skill:
        raise HTTPException(status_code=404, detail="Arbitrage skill not registered")

    return await skill.find_opportunities(min_profit_usd=min_profit_usd)


@router.post("/alpha/whales")
async def monitor_whales(
    chain: str = "ethereum",
    limit: int = 20,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Fetch whale activity."""
    skill = agent.get_skill("alpha")
    if not skill:
        raise HTTPException(status_code=404, detail="Alpha skill not registered")

    return await skill.monitor_whales(chain=chain, limit=limit)


@router.get("/alpha/signals")
async def get_signals(
    signal_type: str | None = None,
    published: bool | None = None,
    limit: int = 20,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Get alpha signals."""
    skill = agent.get_skill("alpha")
    if not skill:
        raise HTTPException(status_code=404, detail="Alpha skill not registered")

    signals = skill.get_signals(
        signal_type=signal_type,
        published=published,
        limit=limit,
    )

    return {"signals": signals, "count": len(signals)}
