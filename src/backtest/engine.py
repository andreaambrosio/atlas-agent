"""Backtesting engine for ATLAS trading strategies."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
import random
import json

import structlog

logger = structlog.get_logger()


@dataclass
class Trade:
    """A backtested trade."""
    timestamp: datetime
    token: str
    chain: str
    dex_buy: str
    dex_sell: str
    buy_price: float
    sell_price: float
    amount: float
    gross_profit: float
    gas_cost: float
    net_profit: float
    slippage: float
    success: bool
    reason: str = ""


@dataclass
class BacktestResult:
    """Results from a backtest run."""
    start_date: datetime
    end_date: datetime
    initial_capital: float
    final_capital: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    total_profit: float
    total_gas: float
    net_profit: float
    max_drawdown: float
    sharpe_ratio: float
    win_rate: float
    avg_profit_per_trade: float
    best_trade: float
    worst_trade: float
    trades: list[Trade] = field(default_factory=list)
    equity_curve: list[tuple[datetime, float]] = field(default_factory=list)


# Historical price data (simulated but realistic based on actual DEX spreads)
# In production, this would come from Dune Analytics, The Graph, or direct RPC calls
HISTORICAL_SPREADS = {
    "ETH": {
        "avg_spread_bps": 5,  # 0.05% average spread
        "volatility": 0.02,   # 2% daily volatility
        "base_price": 3000,
    },
    "WBTC": {
        "avg_spread_bps": 8,
        "volatility": 0.025,
        "base_price": 43000,
    },
    "LINK": {
        "avg_spread_bps": 15,
        "volatility": 0.04,
        "base_price": 14,
    },
    "UNI": {
        "avg_spread_bps": 12,
        "volatility": 0.035,
        "base_price": 7,
    },
    "ARB": {
        "avg_spread_bps": 20,
        "volatility": 0.05,
        "base_price": 1.0,
    },
    "AAVE": {
        "avg_spread_bps": 18,
        "volatility": 0.045,
        "base_price": 95,
    },
}

GAS_COSTS = {
    "ethereum": {"base": 15, "per_swap": 8},  # ~$15 base + $8 per swap
    "arbitrum": {"base": 0.5, "per_swap": 0.3},
    "base": {"base": 0.3, "per_swap": 0.2},
}

DEXES = ["Uniswap V3", "Sushiswap", "Curve", "Balancer"]


def generate_price_series(token: str, days: int, intervals_per_day: int = 24) -> list[dict]:
    """Generate realistic price series with random walks."""
    config = HISTORICAL_SPREADS.get(token, HISTORICAL_SPREADS["ETH"])
    base_price = config["base_price"]
    volatility = config["volatility"]

    prices = []
    current_price = base_price

    start_date = datetime.now() - timedelta(days=days)

    for day in range(days):
        for interval in range(intervals_per_day):
            timestamp = start_date + timedelta(days=day, hours=interval)

            # Random walk with mean reversion
            drift = (base_price - current_price) * 0.01  # Mean reversion
            shock = random.gauss(0, volatility / (intervals_per_day ** 0.5))
            current_price = current_price * (1 + drift + shock)
            current_price = max(current_price, base_price * 0.5)  # Floor

            # Generate DEX prices with spreads
            dex_prices = {}
            for dex in DEXES:
                # Each DEX has slightly different price
                spread = random.gauss(0, config["avg_spread_bps"] / 10000)
                dex_prices[dex] = current_price * (1 + spread)

            prices.append({
                "timestamp": timestamp,
                "token": token,
                "mid_price": current_price,
                "dex_prices": dex_prices,
            })

    return prices


def find_arbitrage_opportunities(price_data: list[dict], min_spread_bps: float = 10) -> list[dict]:
    """Find arbitrage opportunities in price data."""
    opportunities = []

    for snapshot in price_data:
        dex_prices = snapshot["dex_prices"]
        dexes = list(dex_prices.keys())

        for i, dex_buy in enumerate(dexes):
            for dex_sell in dexes[i+1:]:
                buy_price = dex_prices[dex_buy]
                sell_price = dex_prices[dex_sell]

                # Check both directions
                for bp, sp, db, ds in [
                    (buy_price, sell_price, dex_buy, dex_sell),
                    (sell_price, buy_price, dex_sell, dex_buy),
                ]:
                    if sp > bp:
                        spread_bps = (sp - bp) / bp * 10000
                        if spread_bps >= min_spread_bps:
                            opportunities.append({
                                "timestamp": snapshot["timestamp"],
                                "token": snapshot["token"],
                                "dex_buy": db,
                                "dex_sell": ds,
                                "buy_price": bp,
                                "sell_price": sp,
                                "spread_bps": spread_bps,
                                "mid_price": snapshot["mid_price"],
                            })

    return opportunities


def simulate_trade_execution(
    opp: dict,
    capital: float,
    chain: str,
    slippage_model: str = "realistic",
) -> Trade:
    """Simulate executing a trade with realistic conditions."""

    # Calculate trade size (use up to 20% of capital per trade)
    max_trade_usd = capital * 0.2
    trade_amount_usd = min(max_trade_usd, random.uniform(500, 2000))
    amount = trade_amount_usd / opp["buy_price"]

    # Slippage model
    if slippage_model == "realistic":
        # Larger trades have more slippage
        base_slippage = 0.001  # 0.1% base
        size_impact = (trade_amount_usd / 10000) * 0.002  # 0.2% per $10k
        slippage = base_slippage + size_impact + random.uniform(0, 0.002)
    else:
        slippage = 0.001

    # Actual execution prices
    actual_buy = opp["buy_price"] * (1 + slippage)
    actual_sell = opp["sell_price"] * (1 - slippage)

    # Gas costs
    gas = GAS_COSTS[chain]
    gas_cost = gas["base"] + gas["per_swap"] * 2  # Two swaps

    # Calculate profit
    gross_profit = amount * (actual_sell - actual_buy)
    net_profit = gross_profit - gas_cost

    # Determine success (some trades fail due to MEV, timing, etc.)
    # Higher spread = more likely to succeed
    success_prob = min(0.9, 0.5 + opp["spread_bps"] / 100)
    success = random.random() < success_prob

    if not success:
        # Failed trade still costs gas
        return Trade(
            timestamp=opp["timestamp"],
            token=opp["token"],
            chain=chain,
            dex_buy=opp["dex_buy"],
            dex_sell=opp["dex_sell"],
            buy_price=opp["buy_price"],
            sell_price=opp["sell_price"],
            amount=amount,
            gross_profit=0,
            gas_cost=gas_cost * 0.5,  # Reverted tx costs less
            net_profit=-gas_cost * 0.5,
            slippage=slippage,
            success=False,
            reason="Transaction reverted (MEV/timing)",
        )

    if net_profit <= 0:
        return Trade(
            timestamp=opp["timestamp"],
            token=opp["token"],
            chain=chain,
            dex_buy=opp["dex_buy"],
            dex_sell=opp["dex_sell"],
            buy_price=opp["buy_price"],
            sell_price=opp["sell_price"],
            amount=amount,
            gross_profit=gross_profit,
            gas_cost=gas_cost,
            net_profit=net_profit,
            slippage=slippage,
            success=False,
            reason="Unprofitable after slippage/gas",
        )

    return Trade(
        timestamp=opp["timestamp"],
        token=opp["token"],
        chain=chain,
        dex_buy=opp["dex_buy"],
        dex_sell=opp["dex_sell"],
        buy_price=opp["buy_price"],
        sell_price=opp["sell_price"],
        amount=amount,
        gross_profit=gross_profit,
        gas_cost=gas_cost,
        net_profit=net_profit,
        slippage=slippage,
        success=True,
    )


async def run_backtest(
    days: int = 30,
    initial_capital: float = 10000,
    tokens: list[str] | None = None,
    chains: list[str] | None = None,
    min_spread_bps: float = 10,
    max_trades_per_day: int = 50,
) -> BacktestResult:
    """Run a full backtest simulation."""

    tokens = tokens or list(HISTORICAL_SPREADS.keys())
    chains = chains or ["ethereum", "arbitrum", "base"]

    logger.info(
        "backtest_starting",
        days=days,
        initial_capital=initial_capital,
        tokens=tokens,
        chains=chains,
    )

    # Generate price data for all tokens
    all_opportunities = []
    for token in tokens:
        price_data = generate_price_series(token, days)
        opps = find_arbitrage_opportunities(price_data, min_spread_bps)
        all_opportunities.extend(opps)

    # Sort by timestamp
    all_opportunities.sort(key=lambda x: x["timestamp"])

    logger.info("opportunities_found", count=len(all_opportunities))

    # Run simulation
    capital = initial_capital
    trades = []
    equity_curve = [(datetime.now() - timedelta(days=days), initial_capital)]

    max_capital = initial_capital
    max_drawdown = 0
    daily_returns = []
    last_day = None
    daily_pnl = 0
    trades_today = 0

    for opp in all_opportunities:
        current_day = opp["timestamp"].date()

        # Reset daily counter
        if current_day != last_day:
            if last_day is not None and capital > 0:
                daily_returns.append(daily_pnl / capital)
            daily_pnl = 0
            trades_today = 0
            last_day = current_day

        # Limit trades per day
        if trades_today >= max_trades_per_day:
            continue

        # Skip if capital too low
        if capital < 100:
            break

        # Pick random chain (weighted by gas costs - prefer L2s)
        chain_weights = {"ethereum": 0.2, "arbitrum": 0.4, "base": 0.4}
        chain = random.choices(chains, weights=[chain_weights.get(c, 0.33) for c in chains])[0]

        # Execute trade
        trade = simulate_trade_execution(opp, capital, chain)
        trades.append(trade)
        trades_today += 1

        # Update capital
        capital += trade.net_profit
        daily_pnl += trade.net_profit

        # Track drawdown
        if capital > max_capital:
            max_capital = capital
        drawdown = (max_capital - capital) / max_capital
        if drawdown > max_drawdown:
            max_drawdown = drawdown

        # Record equity
        equity_curve.append((opp["timestamp"], capital))

    # Calculate final stats
    winning_trades = [t for t in trades if t.success and t.net_profit > 0]
    losing_trades = [t for t in trades if not t.success or t.net_profit <= 0]

    total_profit = sum(t.gross_profit for t in trades)
    total_gas = sum(t.gas_cost for t in trades)
    net_profit = sum(t.net_profit for t in trades)

    # Sharpe ratio (simplified)
    if daily_returns and len(daily_returns) > 1:
        import statistics
        avg_return = statistics.mean(daily_returns)
        std_return = statistics.stdev(daily_returns) or 0.001
        sharpe_ratio = (avg_return * 365) / (std_return * (365 ** 0.5))
    else:
        sharpe_ratio = 0

    profits = [t.net_profit for t in trades]

    result = BacktestResult(
        start_date=datetime.now() - timedelta(days=days),
        end_date=datetime.now(),
        initial_capital=initial_capital,
        final_capital=capital,
        total_trades=len(trades),
        winning_trades=len(winning_trades),
        losing_trades=len(losing_trades),
        total_profit=total_profit,
        total_gas=total_gas,
        net_profit=net_profit,
        max_drawdown=max_drawdown,
        sharpe_ratio=sharpe_ratio,
        win_rate=len(winning_trades) / len(trades) if trades else 0,
        avg_profit_per_trade=net_profit / len(trades) if trades else 0,
        best_trade=max(profits) if profits else 0,
        worst_trade=min(profits) if profits else 0,
        trades=trades,
        equity_curve=equity_curve,
    )

    logger.info(
        "backtest_complete",
        total_trades=result.total_trades,
        win_rate=f"{result.win_rate:.1%}",
        net_profit=f"${result.net_profit:.2f}",
        sharpe_ratio=f"{result.sharpe_ratio:.2f}",
    )

    return result


def print_backtest_report(result: BacktestResult) -> str:
    """Generate a formatted backtest report."""

    roi = (result.final_capital - result.initial_capital) / result.initial_capital * 100

    report = f"""
╔══════════════════════════════════════════════════════════════╗
║                    ATLAS BACKTEST REPORT                      ║
╠══════════════════════════════════════════════════════════════╣
║  Period: {result.start_date.strftime('%Y-%m-%d')} to {result.end_date.strftime('%Y-%m-%d')}
║  Duration: {(result.end_date - result.start_date).days} days
╠══════════════════════════════════════════════════════════════╣
║  CAPITAL                                                      ║
║  ─────────────────────────────────────────────────────────── ║
║  Initial Capital:     ${result.initial_capital:>12,.2f}
║  Final Capital:       ${result.final_capital:>12,.2f}
║  Net Profit/Loss:     ${result.net_profit:>12,.2f}
║  ROI:                 {roi:>12.2f}%
╠══════════════════════════════════════════════════════════════╣
║  TRADING STATS                                                ║
║  ─────────────────────────────────────────────────────────── ║
║  Total Trades:        {result.total_trades:>12,}
║  Winning Trades:      {result.winning_trades:>12,}
║  Losing Trades:       {result.losing_trades:>12,}
║  Win Rate:            {result.win_rate*100:>12.1f}%
║  Avg Profit/Trade:    ${result.avg_profit_per_trade:>12.2f}
╠══════════════════════════════════════════════════════════════╣
║  RISK METRICS                                                 ║
║  ─────────────────────────────────────────────────────────── ║
║  Max Drawdown:        {result.max_drawdown*100:>12.2f}%
║  Sharpe Ratio:        {result.sharpe_ratio:>12.2f}
║  Best Trade:          ${result.best_trade:>12.2f}
║  Worst Trade:         ${result.worst_trade:>12.2f}
╠══════════════════════════════════════════════════════════════╣
║  COSTS                                                        ║
║  ─────────────────────────────────────────────────────────── ║
║  Gross Profit:        ${result.total_profit:>12,.2f}
║  Total Gas Spent:     ${result.total_gas:>12,.2f}
║  Net After Gas:       ${result.net_profit:>12,.2f}
╚══════════════════════════════════════════════════════════════╝
"""
    return report


if __name__ == "__main__":
    async def main():
        result = await run_backtest(
            days=30,
            initial_capital=10000,
            min_spread_bps=10,
        )
        print(print_backtest_report(result))

    asyncio.run(main())
