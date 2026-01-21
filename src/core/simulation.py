"""Simulation mode for ATLAS agent - generates fake trading activity."""

import asyncio
import random
from datetime import datetime
from decimal import Decimal

import structlog

logger = structlog.get_logger()

# Simulated tokens and their price ranges
TOKENS = [
    {"symbol": "ETH", "price_range": (2800, 3200)},
    {"symbol": "WBTC", "price_range": (42000, 45000)},
    {"symbol": "LINK", "price_range": (12, 16)},
    {"symbol": "UNI", "price_range": (6, 9)},
    {"symbol": "AAVE", "price_range": (80, 120)},
    {"symbol": "ARB", "price_range": (0.8, 1.2)},
]

DEXES = ["Uniswap V3", "Sushiswap", "Curve", "Balancer", "1inch"]
CHAINS = ["ethereum", "arbitrum", "base"]

VULNERABILITY_TYPES = [
    "Reentrancy",
    "Integer Overflow",
    "Access Control",
    "Flash Loan Attack Vector",
    "Price Oracle Manipulation",
    "Unchecked External Call",
]

WHALE_ACTIONS = [
    "Large accumulation detected",
    "Whale sold position",
    "New whale wallet identified",
    "Smart money moving",
    "Insider accumulation pattern",
]


class SimulationEngine:
    """Generates simulated trading opportunities and results."""

    def __init__(self):
        self.total_profit = Decimal("0")
        self.total_gas = Decimal("0")
        self.action_count = 0

    async def generate_arbitrage_opportunity(self) -> dict:
        """Generate a fake arbitrage opportunity."""
        token = random.choice(TOKENS)
        dex_buy = random.choice(DEXES)
        dex_sell = random.choice([d for d in DEXES if d != dex_buy])
        chain = random.choice(CHAINS)

        base_price = random.uniform(*token["price_range"])
        spread_pct = random.uniform(0.1, 0.8)  # 0.1% to 0.8% spread

        buy_price = base_price
        sell_price = base_price * (1 + spread_pct / 100)

        amount = random.uniform(0.5, 5.0)
        profit_usd = amount * (sell_price - buy_price)
        gas_cost = random.uniform(2, 15)

        return {
            "type": "arbitrage",
            "token": token["symbol"],
            "chain": chain,
            "dex_buy": dex_buy,
            "dex_sell": dex_sell,
            "buy_price": round(buy_price, 2),
            "sell_price": round(sell_price, 2),
            "amount": round(amount, 4),
            "profit_usd": round(profit_usd, 2),
            "gas_cost_usd": round(gas_cost, 2),
            "net_profit": round(profit_usd - gas_cost, 2),
            "spread_pct": round(spread_pct, 3),
        }

    async def generate_audit_finding(self) -> dict:
        """Generate a fake contract audit finding."""
        vuln_type = random.choice(VULNERABILITY_TYPES)
        severity = random.choice(["Critical", "High", "Medium", "Low"])

        severity_rewards = {
            "Critical": (5000, 25000),
            "High": (1000, 5000),
            "Medium": (200, 1000),
            "Low": (50, 200),
        }

        reward_range = severity_rewards[severity]
        potential_reward = random.uniform(*reward_range)

        contract_addr = "0x" + "".join(random.choices("0123456789abcdef", k=40))

        return {
            "type": "audit",
            "contract": contract_addr,
            "chain": random.choice(CHAINS),
            "vulnerability": vuln_type,
            "severity": severity,
            "potential_reward_usd": round(potential_reward, 2),
            "platform": random.choice(["Immunefi", "Code4rena", "Sherlock"]),
            "confidence": random.uniform(0.6, 0.95),
        }

    async def generate_alpha_signal(self) -> dict:
        """Generate a fake alpha/whale tracking signal."""
        token = random.choice(TOKENS)
        action = random.choice(WHALE_ACTIONS)

        whale_addr = "0x" + "".join(random.choices("0123456789abcdef", k=40))
        amount_usd = random.uniform(100000, 5000000)

        signal_type = "bullish" if "accumulation" in action.lower() or "moving" in action.lower() else "bearish"

        return {
            "type": "alpha",
            "token": token["symbol"],
            "chain": random.choice(CHAINS),
            "whale_address": whale_addr,
            "action": action,
            "amount_usd": round(amount_usd, 2),
            "signal_type": signal_type,
            "confidence": random.uniform(0.5, 0.9),
            "time_horizon": random.choice(["1h", "4h", "24h", "7d"]),
        }

    async def execute_simulated_action(self, action_type: str) -> dict:
        """Execute a simulated action and return results."""
        self.action_count += 1

        # Random success rate based on action type
        success_rates = {
            "arbitrage": 0.75,
            "audit": 0.30,  # Findings aren't always valid
            "alpha": 0.85,
        }

        success = random.random() < success_rates.get(action_type, 0.5)

        if action_type == "arbitrage":
            opp = await self.generate_arbitrage_opportunity()
            if success and opp["net_profit"] > 0:
                self.total_profit += Decimal(str(opp["net_profit"]))
                self.total_gas += Decimal(str(opp["gas_cost_usd"]))
                return {
                    "success": True,
                    "action_type": "execute_arbitrage",
                    "skill": "arbitrage",
                    "profit": opp["net_profit"],
                    "gas_cost": opp["gas_cost_usd"],
                    "details": opp,
                }
            else:
                return {
                    "success": False,
                    "action_type": "execute_arbitrage",
                    "skill": "arbitrage",
                    "error": "Opportunity expired or slippage too high",
                    "details": opp,
                }

        elif action_type == "audit":
            finding = await self.generate_audit_finding()
            if success:
                # Only high/critical findings get submitted
                if finding["severity"] in ["Critical", "High"]:
                    reward = finding["potential_reward_usd"] * random.uniform(0.5, 1.0)
                    self.total_profit += Decimal(str(reward))
                    return {
                        "success": True,
                        "action_type": "submit_finding",
                        "skill": "auditor",
                        "profit": round(reward, 2),
                        "details": finding,
                    }
            return {
                "success": True,
                "action_type": "scan_contract",
                "skill": "auditor",
                "profit": None,
                "details": finding,
            }

        elif action_type == "alpha":
            signal = await self.generate_alpha_signal()
            return {
                "success": True,
                "action_type": "publish_signal",
                "skill": "alpha",
                "profit": None,
                "details": signal,
            }

        return {"success": False, "error": "Unknown action type"}


async def run_simulation_loop(agent, interval: int = 10):
    """Run the simulation loop that generates fake activity."""
    sim = SimulationEngine()

    logger.info("simulation_started", interval=interval)

    action_weights = {
        "arbitrage": 0.5,  # 50% arbitrage
        "audit": 0.25,     # 25% auditing
        "alpha": 0.25,     # 25% alpha signals
    }

    while agent._running:
        try:
            # Pick random action type based on weights
            action_type = random.choices(
                list(action_weights.keys()),
                weights=list(action_weights.values()),
            )[0]

            # Execute simulated action
            result = await sim.execute_simulated_action(action_type)

            # Log the result
            if result.get("success"):
                logger.info(
                    "simulation_action",
                    skill=result.get("skill"),
                    action=result.get("action_type"),
                    profit=result.get("profit"),
                    details=result.get("details", {}).get("token") or result.get("details", {}).get("vulnerability"),
                )
            else:
                logger.debug(
                    "simulation_action_failed",
                    skill=result.get("skill"),
                    error=result.get("error"),
                )

            # Store in database
            from src.models.database import get_async_session, Action as ActionModel

            async for session in get_async_session():
                action_record = ActionModel(
                    skill=result.get("skill", "unknown"),
                    action_type=result.get("action_type", "unknown"),
                    params=result.get("details", {}),
                    result=result,
                    success=result.get("success", False),
                    profit=Decimal(str(result.get("profit", 0) or 0)),
                    gas_cost=Decimal(str(result.get("gas_cost", 0) or 0)),
                    error=result.get("error"),
                    chain=result.get("details", {}).get("chain", "ethereum"),
                )
                session.add(action_record)
                await session.commit()
                break

            # Update agent action history
            from src.core.memory import ActionResult

            action_result = ActionResult(
                success=result.get("success", False),
                action_type=result.get("action_type", "unknown"),
                skill=result.get("skill", "unknown"),
                params=result.get("details", {}),
                result=result,
                profit=result.get("profit"),
                gas_cost=result.get("gas_cost"),
                error=result.get("error"),
            )
            agent._action_history.append(action_result)

            # Keep history manageable
            if len(agent._action_history) > 100:
                agent._action_history = agent._action_history[-100:]

            await asyncio.sleep(interval + random.uniform(-2, 2))

        except Exception as e:
            logger.error("simulation_error", error=str(e))
            await asyncio.sleep(5)

    logger.info(
        "simulation_stopped",
        total_profit=str(sim.total_profit),
        total_gas=str(sim.total_gas),
        action_count=sim.action_count,
    )
