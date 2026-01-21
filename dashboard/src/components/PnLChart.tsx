import React, { useEffect, useRef, useState } from 'react';

interface PnLDataPoint {
  timestamp: number;
  pnl: number;
  cumulative: number;
  trades: number;
}

interface PnLChartProps {
  data: PnLDataPoint[];
  height?: number;
}

const PnLChart: React.FC<PnLChartProps> = ({ data, height = 200 }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [stats, setStats] = useState({
    total: 0,
    today: 0,
    winRate: 0,
    maxDrawdown: 0,
    sharpe: 0,
  });

  useEffect(() => {
    if (data.length === 0) return;

    // Calculate stats
    const total = data[data.length - 1]?.cumulative || 0;
    const todayStart = new Date();
    todayStart.setHours(0, 0, 0, 0);
    const todayData = data.filter(d => d.timestamp >= todayStart.getTime());
    const today = todayData.reduce((sum, d) => sum + d.pnl, 0);

    const wins = data.filter(d => d.pnl > 0).length;
    const winRate = data.length > 0 ? (wins / data.length) * 100 : 0;

    // Max drawdown
    let peak = 0;
    let maxDrawdown = 0;
    data.forEach(d => {
      if (d.cumulative > peak) peak = d.cumulative;
      const drawdown = peak > 0 ? ((peak - d.cumulative) / peak) * 100 : 0;
      if (drawdown > maxDrawdown) maxDrawdown = drawdown;
    });

    // Simplified Sharpe (daily returns)
    const returns = data.slice(1).map((d, i) => d.cumulative - data[i].cumulative);
    const avgReturn = returns.reduce((a, b) => a + b, 0) / (returns.length || 1);
    const stdDev = Math.sqrt(
      returns.reduce((sum, r) => sum + Math.pow(r - avgReturn, 2), 0) / (returns.length || 1)
    );
    const sharpe = stdDev > 0 ? (avgReturn / stdDev) * Math.sqrt(365) : 0;

    setStats({ total, today, winRate, maxDrawdown, sharpe });
  }, [data]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || data.length === 0) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();

    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const width = rect.width;
    const padding = { top: 20, right: 10, bottom: 30, left: 60 };
    const chartWidth = width - padding.left - padding.right;
    const chartHeight = height - padding.top - padding.bottom;

    // Clear
    ctx.fillStyle = '#0d1117';
    ctx.fillRect(0, 0, width, height);

    // Calculate range
    const values = data.map(d => d.cumulative);
    const minVal = Math.min(0, ...values);
    const maxVal = Math.max(0, ...values);
    const range = maxVal - minVal || 1;

    const getX = (i: number) => padding.left + (i / (data.length - 1)) * chartWidth;
    const getY = (val: number) => padding.top + chartHeight - ((val - minVal) / range) * chartHeight;

    // Draw zero line
    const zeroY = getY(0);
    ctx.strokeStyle = '#484f58';
    ctx.lineWidth = 1;
    ctx.setLineDash([5, 5]);
    ctx.beginPath();
    ctx.moveTo(padding.left, zeroY);
    ctx.lineTo(width - padding.right, zeroY);
    ctx.stroke();
    ctx.setLineDash([]);

    // Draw area fill
    ctx.beginPath();
    ctx.moveTo(getX(0), zeroY);
    data.forEach((d, i) => {
      ctx.lineTo(getX(i), getY(d.cumulative));
    });
    ctx.lineTo(getX(data.length - 1), zeroY);
    ctx.closePath();

    // Gradient fill
    const gradient = ctx.createLinearGradient(0, padding.top, 0, height - padding.bottom);
    const lastValue = data[data.length - 1]?.cumulative || 0;
    if (lastValue >= 0) {
      gradient.addColorStop(0, 'rgba(63, 185, 80, 0.3)');
      gradient.addColorStop(1, 'rgba(63, 185, 80, 0.0)');
    } else {
      gradient.addColorStop(0, 'rgba(248, 81, 73, 0.0)');
      gradient.addColorStop(1, 'rgba(248, 81, 73, 0.3)');
    }
    ctx.fillStyle = gradient;
    ctx.fill();

    // Draw line
    ctx.beginPath();
    ctx.strokeStyle = lastValue >= 0 ? '#3fb950' : '#f85149';
    ctx.lineWidth = 2;
    data.forEach((d, i) => {
      const x = getX(i);
      const y = getY(d.cumulative);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Draw trade dots
    data.forEach((d, i) => {
      if (d.trades > 0) {
        const x = getX(i);
        const y = getY(d.cumulative);
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fillStyle = d.pnl >= 0 ? '#3fb950' : '#f85149';
        ctx.fill();
      }
    });

    // Y-axis labels
    ctx.fillStyle = '#8b949e';
    ctx.font = '11px monospace';
    ctx.textAlign = 'right';

    const ySteps = 5;
    for (let i = 0; i <= ySteps; i++) {
      const val = minVal + (range * i) / ySteps;
      const y = getY(val);
      ctx.fillText(`$${val.toFixed(0)}`, padding.left - 5, y + 4);
    }

  }, [data, height]);

  const formatNumber = (num: number) => {
    if (num >= 0) return `+$${num.toFixed(2)}`;
    return `-$${Math.abs(num).toFixed(2)}`;
  };

  return (
    <div style={styles.container}>
      <div style={styles.header}>
        <span style={styles.title}>Portfolio Performance</span>
        <div style={styles.statsRow}>
          <div style={styles.stat}>
            <span style={styles.statLabel}>Total P&L</span>
            <span style={{ ...styles.statValue, color: stats.total >= 0 ? '#3fb950' : '#f85149' }}>
              {formatNumber(stats.total)}
            </span>
          </div>
          <div style={styles.stat}>
            <span style={styles.statLabel}>Today</span>
            <span style={{ ...styles.statValue, color: stats.today >= 0 ? '#3fb950' : '#f85149' }}>
              {formatNumber(stats.today)}
            </span>
          </div>
          <div style={styles.stat}>
            <span style={styles.statLabel}>Win Rate</span>
            <span style={styles.statValue}>{stats.winRate.toFixed(1)}%</span>
          </div>
          <div style={styles.stat}>
            <span style={styles.statLabel}>Max DD</span>
            <span style={{ ...styles.statValue, color: '#f85149' }}>
              {stats.maxDrawdown.toFixed(1)}%
            </span>
          </div>
          <div style={styles.stat}>
            <span style={styles.statLabel}>Sharpe</span>
            <span style={{ ...styles.statValue, color: stats.sharpe >= 1 ? '#3fb950' : '#8b949e' }}>
              {stats.sharpe.toFixed(2)}
            </span>
          </div>
        </div>
      </div>
      <canvas ref={canvasRef} style={{ ...styles.canvas, height }} />
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  container: {
    background: '#0d1117',
    borderRadius: '8px',
    border: '1px solid #30363d',
    overflow: 'hidden',
  },
  header: {
    padding: '16px',
    borderBottom: '1px solid #21262d',
  },
  title: {
    fontSize: '14px',
    fontWeight: 'bold',
    color: '#f0f6fc',
    display: 'block',
    marginBottom: '12px',
  },
  statsRow: {
    display: 'flex',
    gap: '24px',
    flexWrap: 'wrap',
  },
  stat: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
  },
  statLabel: {
    fontSize: '11px',
    color: '#8b949e',
    textTransform: 'uppercase',
  },
  statValue: {
    fontSize: '16px',
    fontWeight: 'bold',
    fontFamily: 'monospace',
    color: '#f0f6fc',
  },
  canvas: {
    width: '100%',
  },
};

export default PnLChart;
