import React, { useEffect, useState } from 'react';

interface WalletViewProps {
  apiUrl: string;
}

interface Balance {
  address: string;
  chain: string;
  balances: { [key: string]: string };
}

const WalletView: React.FC<WalletViewProps> = ({ apiUrl }) => {
  const [balance, setBalance] = useState<Balance | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchBalance();
    const interval = setInterval(fetchBalance, 30000);
    return () => clearInterval(interval);
  }, []);

  const fetchBalance = async () => {
    try {
      const response = await fetch(`${apiUrl}/api/v1/wallet/balance?chain=ethereum`);
      if (!response.ok) throw new Error('Failed to fetch balance');
      const data = await response.json();
      setBalance(data);
    } catch (err) {
      console.error('Failed to fetch balance:', err);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return <div style={styles.card}>Loading wallet...</div>;
  }

  return (
    <div style={styles.card}>
      <h2 style={styles.title}>Wallet</h2>

      {balance && (
        <>
          <div style={styles.address}>
            {balance.address.slice(0, 10)}...{balance.address.slice(-8)}
          </div>

          <div style={styles.chain}>Chain: {balance.chain}</div>

          <div style={styles.balances}>
            {Object.entries(balance.balances).map(([token, amount]) => (
              <div key={token} style={styles.balanceRow}>
                <span>{token}</span>
                <span style={styles.amount}>
                  {parseFloat(amount).toFixed(4)}
                </span>
              </div>
            ))}
          </div>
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
  address: {
    fontFamily: 'monospace',
    color: '#00ff88',
    marginBottom: '0.5rem',
    fontSize: '0.9rem',
  },
  chain: {
    color: '#888',
    fontSize: '0.8rem',
    marginBottom: '1rem',
    textTransform: 'capitalize',
  },
  balances: {
    borderTop: '1px solid #2a2a4e',
    paddingTop: '1rem',
  },
  balanceRow: {
    display: 'flex',
    justifyContent: 'space-between',
    padding: '0.5rem 0',
    borderBottom: '1px solid #2a2a4e',
  },
  amount: {
    fontFamily: 'monospace',
    color: '#00ff88',
  },
};

export default WalletView;
