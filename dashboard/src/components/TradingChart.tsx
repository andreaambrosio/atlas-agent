import React, { useEffect, useRef, useState } from 'react';

interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

interface Trade {
  time: number;
  price: number;
  amount: number;
  side: 'buy' | 'sell';
  profit?: number;
}

interface TradingChartProps {
  data: Candle[];
  trades?: Trade[];
  height?: number;
  showVolume?: boolean;
}

const TradingChart: React.FC<TradingChartProps> = ({
  data,
  trades = [],
  height = 400,
  showVolume = true,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [hoveredCandle, setHoveredCandle] = useState<Candle | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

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
    const chartHeight = showVolume ? height * 0.75 : height;
    const volumeHeight = showVolume ? height * 0.2 : 0;
    const padding = { top: 20, right: 60, bottom: 30, left: 10 };

    // Calculate price range
    const prices = data.flatMap(c => [c.high, c.low]);
    const minPrice = Math.min(...prices);
    const maxPrice = Math.max(...prices);
    const priceRange = maxPrice - minPrice;
    const pricePadding = priceRange * 0.1;

    // Calculate volume range
    const volumes = data.map(c => c.volume);
    const maxVolume = Math.max(...volumes);

    // Clear canvas
    ctx.fillStyle = '#0d1117';
    ctx.fillRect(0, 0, width, height);

    // Draw grid
    ctx.strokeStyle = '#21262d';
    ctx.lineWidth = 1;

    // Horizontal grid lines
    for (let i = 0; i <= 5; i++) {
      const y = padding.top + (chartHeight - padding.top) * (i / 5);
      ctx.beginPath();
      ctx.moveTo(padding.left, y);
      ctx.lineTo(width - padding.right, y);
      ctx.stroke();

      // Price labels
      const price = maxPrice + pricePadding - ((maxPrice - minPrice + 2 * pricePadding) * (i / 5));
      ctx.fillStyle = '#8b949e';
      ctx.font = '11px monospace';
      ctx.textAlign = 'left';
      ctx.fillText(price.toFixed(2), width - padding.right + 5, y + 4);
    }

    // Calculate candle dimensions
    const candleCount = data.length;
    const availableWidth = width - padding.left - padding.right;
    const candleWidth = Math.max(3, Math.min(15, availableWidth / candleCount * 0.8));
    const candleSpacing = availableWidth / candleCount;

    // Draw candles
    data.forEach((candle, i) => {
      const x = padding.left + i * candleSpacing + candleSpacing / 2;

      const yScale = (price: number) => {
        return padding.top + (chartHeight - padding.top) *
          (1 - (price - minPrice + pricePadding) / (maxPrice - minPrice + 2 * pricePadding));
      };

      const isGreen = candle.close >= candle.open;
      const color = isGreen ? '#3fb950' : '#f85149';

      // Wick
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, yScale(candle.high));
      ctx.lineTo(x, yScale(candle.low));
      ctx.stroke();

      // Body
      ctx.fillStyle = color;
      const bodyTop = yScale(Math.max(candle.open, candle.close));
      const bodyBottom = yScale(Math.min(candle.open, candle.close));
      const bodyHeight = Math.max(1, bodyBottom - bodyTop);

      ctx.fillRect(
        x - candleWidth / 2,
        bodyTop,
        candleWidth,
        bodyHeight
      );

      // Volume bars
      if (showVolume) {
        const volumeY = chartHeight + 10;
        const volumeBarHeight = (candle.volume / maxVolume) * volumeHeight * 0.8;
        ctx.fillStyle = isGreen ? 'rgba(63, 185, 80, 0.3)' : 'rgba(248, 81, 73, 0.3)';
        ctx.fillRect(
          x - candleWidth / 2,
          volumeY + volumeHeight - volumeBarHeight,
          candleWidth,
          volumeBarHeight
        );
      }
    });

    // Draw trade markers
    trades.forEach(trade => {
      const candleIndex = data.findIndex(c => c.time === trade.time);
      if (candleIndex === -1) return;

      const x = padding.left + candleIndex * candleSpacing + candleSpacing / 2;
      const y = padding.top + (chartHeight - padding.top) *
        (1 - (trade.price - minPrice + pricePadding) / (maxPrice - minPrice + 2 * pricePadding));

      // Triangle marker
      ctx.beginPath();
      if (trade.side === 'buy') {
        ctx.fillStyle = '#58a6ff';
        ctx.moveTo(x, y + 8);
        ctx.lineTo(x - 6, y + 16);
        ctx.lineTo(x + 6, y + 16);
      } else {
        ctx.fillStyle = '#f0883e';
        ctx.moveTo(x, y - 8);
        ctx.lineTo(x - 6, y - 16);
        ctx.lineTo(x + 6, y - 16);
      }
      ctx.closePath();
      ctx.fill();

      // Profit label
      if (trade.profit !== undefined) {
        ctx.fillStyle = trade.profit >= 0 ? '#3fb950' : '#f85149';
        ctx.font = 'bold 10px monospace';
        ctx.textAlign = 'center';
        const profitText = `${trade.profit >= 0 ? '+' : ''}$${trade.profit.toFixed(2)}`;
        ctx.fillText(profitText, x, trade.side === 'buy' ? y + 28 : y - 20);
      }
    });

    // Draw crosshair if hovering
    if (hoveredCandle) {
      ctx.strokeStyle = '#484f58';
      ctx.setLineDash([5, 5]);
      ctx.beginPath();
      ctx.moveTo(mousePos.x, padding.top);
      ctx.lineTo(mousePos.x, chartHeight);
      ctx.moveTo(padding.left, mousePos.y);
      ctx.lineTo(width - padding.right, mousePos.y);
      ctx.stroke();
      ctx.setLineDash([]);
    }

  }, [data, trades, height, showVolume, hoveredCandle, mousePos]);

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas || data.length === 0) return;

    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    setMousePos({ x, y });

    const padding = { left: 10, right: 60 };
    const availableWidth = rect.width - padding.left - padding.right;
    const candleSpacing = availableWidth / data.length;
    const candleIndex = Math.floor((x - padding.left) / candleSpacing);

    if (candleIndex >= 0 && candleIndex < data.length) {
      setHoveredCandle(data[candleIndex]);
    }
  };

  return (
    <div style={styles.container}>
      <div style={styles.header}>
        <span style={styles.title}>ETH/USD</span>
        {hoveredCandle && (
          <div style={styles.ohlc}>
            <span>O: <span style={{ color: '#8b949e' }}>{hoveredCandle.open.toFixed(2)}</span></span>
            <span>H: <span style={{ color: '#3fb950' }}>{hoveredCandle.high.toFixed(2)}</span></span>
            <span>L: <span style={{ color: '#f85149' }}>{hoveredCandle.low.toFixed(2)}</span></span>
            <span>C: <span style={{ color: hoveredCandle.close >= hoveredCandle.open ? '#3fb950' : '#f85149' }}>
              {hoveredCandle.close.toFixed(2)}
            </span></span>
            <span>Vol: <span style={{ color: '#8b949e' }}>{hoveredCandle.volume.toLocaleString()}</span></span>
          </div>
        )}
      </div>
      <canvas
        ref={canvasRef}
        style={{ ...styles.canvas, height }}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoveredCandle(null)}
      />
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
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '12px 16px',
    borderBottom: '1px solid #21262d',
  },
  title: {
    fontSize: '14px',
    fontWeight: 'bold',
    color: '#f0f6fc',
  },
  ohlc: {
    display: 'flex',
    gap: '16px',
    fontSize: '12px',
    fontFamily: 'monospace',
    color: '#f0f6fc',
  },
  canvas: {
    width: '100%',
    cursor: 'crosshair',
  },
};

export default TradingChart;
