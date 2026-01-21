import React, { useEffect, useState } from 'react';

interface EarningsChartProps {
  apiUrl: string;
}

interface Earnings {
  total_usd: number;
  net_profit_usd: number;
  gas_spent_usd: number;
  transaction_count: number;
  by_skill: { [key: string]: number };
}

const EarningsChart: React.FC<EarningsChartProps> = ({ apiUrl }) => {
  const [earnings, setEarnings] = useState<Earnings | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchEarnings();
    const interval = setInterval(fetchEarnings, 30000);
    return () => clearInterval(interval);
  }, []);

  const fetchEarnings = async () => {
    try {
      const response = await fetch(`${apiUrl}/api/v1/metrics/earnings`);
      if (!response.ok) throw new Error('Failed to fetch earnings');
      const data = await response.json();
      setEarnings(data);
    } catch (err) {
      console.error('Failed to fetch earnings:', err);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return <div style={styles.card}>Loading earnings...</div>;
  }

  return (
    <div style={styles.card}>
      <h2 style={styles.title}>Earnings</h2>

      {earnings && (
        <>
          <div style={styles.mainStat}>
            <span style={styles.label}>Net Profit</span>
            <span style={{
              ...styles.value,
              color: parseFloat(String(earnings.net_profit_usd)) >= 0 ? '#00ff88' : '#ff4444',
            }}>
              ${parseFloat(String(earnings.net_profit_usd)).toFixed(2)}
            </span>
          </div>

          <div style={styles.stats}>
            <div style={styles.statRow}>
              <span>Gross Earnings</span>
              <span>${parseFloat(String(earnings.total_usd)).toFixed(2)}</span>
            </div>
            <div style={styles.statRow}>
              <span>Gas Spent</span>
              <span style={{ color: '#ff4444' }}>
                -${parseFloat(String(earnings.gas_spent_usd)).toFixed(2)}
              </span>
            </div>
            <div style={styles.statRow}>
              <span>Transactions</span>
              <span>{earnings.transaction_count}</span>
            </div>
          </div>

          {Object.keys(earnings.by_skill).length > 0 && (
            <div style={styles.breakdown}>
              <h3 style={styles.breakdownTitle}>By Skill</h3>
              {Object.entries(earnings.by_skill).map(([skill, amount]) => (
                <div key={skill} style={styles.statRow}>
                  <span style={{ textTransform: 'capitalize' }}>{skill}</span>
                  <span>${parseFloat(String(amount)).toFixed(2)}</span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  card: {
    background: '#1a1a2e',
    borderRadius: '8px',
    padding: '1.5rem',
    border: '1px solid #2a2a4e',
  },
  title: {
    fontSize: '1.1rem',
    marginBottom: '1rem',
    color: '#fff',
  },
  mainStat: {
    textAlign: 'center',
    padding: '1rem 0',
    marginBottom: '1rem',
    borderBottom: '1px solid #2a2a4e',
  },
  label: {
    display: 'block',
    color: '#888',
    fontSize: '0.9rem',
    marginBottom: '0.5rem',
  },
  value: {
    fontSize: '2rem',
    fontWeight: 'bold',
  },
  stats: {
    marginBottom: '1rem',
  },
  statRow: {
    display: 'flex',
    justifyContent: 'space-between',
    padding: '0.5rem 0',
    color: '#aaa',
  },
  breakdown: {
    borderTop: '1px solid #2a2a4e',
    paddingTop: '1rem',
  },
  breakdownTitle: {
    color: '#fff',
    fontSize: '0.9rem',
    marginBottom: '0.5rem',
  },
};

export default EarningsChart;
