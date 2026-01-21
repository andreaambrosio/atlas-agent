"""Wallet management endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.api.routes.agent import get_agent
from src.core.agent import AtlasAgent
from src.models.schemas import WalletBalanceResponse

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("/address")
async def get_address(agent: AtlasAgent = Depends(get_agent)) -> dict[str, str]:
    """Get the agent's wallet address."""
    return {"address": agent.wallet.address}


@router.get("/balance", response_model=WalletBalanceResponse)
async def get_balance(
    chain: str = "ethereum",
    agent: AtlasAgent = Depends(get_agent),
) -> WalletBalanceResponse:
    """Get wallet balances for a specific chain."""
    try:
        balances = await agent.wallet.get_all_balances(chain=chain)
        return WalletBalanceResponse(
            address=agent.wallet.address,
            chain=chain,
            balances={k: str(v) for k, v in balances.items()},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/balances")
async def get_all_balances(
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Get wallet balances across all supported chains."""
    chains = ["ethereum", "base", "arbitrum"]
    all_balances = {}

    for chain in chains:
        try:
            balances = await agent.wallet.get_all_balances(chain=chain)
            all_balances[chain] = {k: str(v) for k, v in balances.items()}
        except Exception as e:
            all_balances[chain] = {"error": str(e)}

    return {
        "address": agent.wallet.address,
        "balances": all_balances,
    }


@router.get("/transactions")
async def get_transactions(
    limit: int = 20,
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Get recent wallet transactions (from action history)."""
    # Filter actions that have tx_hash
    transactions = [
        a for a in agent._action_history
        if a.result and a.result.get("tx_hash")
    ][-limit:]

    return {
        "address": agent.wallet.address,
        "count": len(transactions),
        "transactions": [
            {
                "tx_hash": a.result.get("tx_hash"),
                "skill": a.skill,
                "action": a.action_type,
                "success": a.success,
                "gas_cost": float(a.gas_cost) if a.gas_cost else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in transactions
        ],
    }


@router.post("/send")
async def send_eth(
    to: str,
    amount: float,
    chain: str = "ethereum",
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Send ETH to an address. Use with caution!"""
    try:
        receipt = await agent.wallet.send_eth(
            to=to,
            amount=Decimal(str(amount)),
            chain=chain,
        )

        return {
            "success": True,
            "tx_hash": receipt["transactionHash"].hex(),
            "gas_used": receipt["gasUsed"],
            "block_number": receipt["blockNumber"],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send-token")
async def send_token(
    token: str,
    to: str,
    amount: float,
    chain: str = "ethereum",
    agent: AtlasAgent = Depends(get_agent),
) -> dict[str, Any]:
    """Send ERC20 tokens to an address. Use with caution!"""
    try:
        receipt = await agent.wallet.send_token(
            token=token,
            to=to,
            amount=Decimal(str(amount)),
            chain=chain,
        )

        return {
            "success": True,
            "tx_hash": receipt["transactionHash"].hex(),
            "gas_used": receipt["gasUsed"],
            "block_number": receipt["blockNumber"],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
