"""Metrics and reporting endpoints."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends

from src.api.routes.agent import get_agent
from src.core.agent import AtlasAgent
from src.models.schemas import EarningsReportResponse, MetricsResponse

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/earnings", response_model=EarningsReportResponse)
async def get_earnings(
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    agent: AtlasAgent = Depends(get_agent),
) -> EarningsReportResponse:
    """Get earnings report for a period."""
    report = await agent.report_earnings(
        start_date=start_date,
        end_date=end_date,
    )

    return EarningsReportResponse(
        total_usd=report.total_usd,
        by_skill=report.by_skill,
        by_chain=report.by_chain,
        period_start=report.period_start,
        period_end=report.period_end,
        transaction_count=report.transaction_count,
        gas_spent_usd=report.gas_spent_usd,
        net_profit_usd=report.net_profit_usd,
    )


@router.get("/performance", response_model=MetricsResponse)
async def get_performance(
    agent: AtlasAgent = Depends(get_agent),
) -> MetricsResponse:
    """Get overall performance metrics."""
    actions = agent._action_history
    successful = [a for a in actions if a.success]
    failed = [a for a in actions if not a.success]

    total_earnings = sum(
        Decimal(str(a.profit or 0))
        for a in successful
        if a.profit
    )

    total_gas = sum(
        Decimal(str(a.gas_cost or 0))
        for a in actions
        if a.gas_cost
    )

    # Count by skill
    actions_by_skill: dict[str, int] = {}
    earnings_by_skill: dict[str, Decimal] = {}

    for action in actions:
        actions_by_skill[action.skill] = actions_by_skill.get(action.skill, 0) + 1
        if action.success and action.profit:
            earnings_by_skill[action.skill] = (
                earnings_by_skill.get(action.skill, Decimal("0"))
                + Decimal(str(action.profit))
            )

    return MetricsResponse(
        total_actions=len(actions),
        successful_actions=len(successful),
        failed_actions=len(failed),
        total_earnings_usd=total_earnings,
        total_gas_spent_usd=total_gas,
        net_profit_usd=total_earnings - total_gas,
        actions_by_skill=actions_by_skill,
        earnings_by_skill=earnings_by_skill,
    )


@router.get("/summary")
async def get_summary(agent: AtlasAgent = Depends(get_agent)) -> dict[str, Any]:
    """Get a summary of all metrics."""
    status = agent.get_status()
    report = await agent.report_earnings()

    # Skill-specific stats
    skill_stats = {}
    for skill_name in agent.list_skills():
        skill = agent.get_skill(skill_name)
        if skill and hasattr(skill, "get_stats"):
            try:
                skill_stats[skill_name] = skill.get_stats() if callable(getattr(skill, "get_stats", None)) else {}
            except Exception:
                skill_stats[skill_name] = {}

    return {
        "agent": status,
        "earnings": {
            "total_usd": float(report.total_usd),
            "net_profit_usd": float(report.net_profit_usd),
            "gas_spent_usd": float(report.gas_spent_usd),
            "transaction_count": report.transaction_count,
        },
        "skills": skill_stats,
    }


@router.get("/history")
async def get_action_history(
    skill: str | None = None,
    success: bool | None = None,
    limit: int = 100,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Get detailed action history."""
    actions = agent._action_history.copy()

    if skill:
        actions = [a for a in actions if a.skill == skill]

    if success is not None:
        actions = [a for a in actions if a.success == success]

    actions = actions[-limit:]

    return {
        "count": len(actions),
        "actions": [
            {
                "skill": a.skill,
                "action_type": a.action_type,
                "params": a.params,
                "result": a.result,
                "success": a.success,
                "profit": float(a.profit) if a.profit else None,
                "gas_cost": float(a.gas_cost) if a.gas_cost else None,
                "error": a.error,
                "created_at": a.created_at.isoformat(),
            }
            for a in actions
        ],
    }
