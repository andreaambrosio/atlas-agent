import React, { useEffect, useState } from 'react';

interface ActionLogProps {
  apiUrl: string;
  limit?: number;
}

interface Action {
  skill: string;
  action_type: string;
  success: boolean;
  profit: number | null;
  error: string | null;
  created_at: string;
}

const ActionLog: React.FC<ActionLogProps> = ({ apiUrl, limit = 20 }) => {
  const [actions, setActions] = useState<Action[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchActions();
    const interval = setInterval(fetchActions, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchActions = async () => {
    try {
      const response = await fetch(`${apiUrl}/api/v1/agent/actions?limit=${limit}`);
      if (!response.ok) throw new Error('Failed to fetch actions');
      const data = await response.json();
      setActions(data.actions);
    } catch (err) {
      console.error('Failed to fetch actions:', err);
    } finally {
      setLoading(false);
    }
  };

  const formatTime = (timestamp: string) => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString();
  };

  if (loading) {
    return <div style={styles.card}>Loading actions...</div>;
  }

  return (
    <div style={styles.card}>
      <h2 style={styles.title}>Recent Actions</h2>

      {actions.length === 0 ? (
        <p style={styles.empty}>No actions yet</p>
      ) : (
        <div style={styles.list}>
          {actions.map((action, index) => (
            <div key={index} style={styles.action}>
              <div style={styles.actionHeader}>
                <span style={styles.skill}>{action.skill}</span>
                <span style={{
                  ...styles.status,
                  color: action.success ? '#00ff88' : '#ff4444',
                }}>
                  {action.success ? 'Success' : 'Failed'}
                </span>
              </div>
              <div style={styles.actionBody}>
                <span style={styles.actionType}>{action.action_type}</span>
                {action.profit !== null && (
                  <span style={styles.profit}>
                    +${action.profit.toFixed(2)}
                  </span>
                )}
              </div>
              {action.error && (
                <div style={styles.error}>{action.error}</div>
              )}
              <div style={styles.time}>{formatTime(action.created_at)}</div>
            </div>
          ))}
        </div>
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
    gridColumn: 'span 2',
  },
  title: {
    fontSize: '1.1rem',
    marginBottom: '1rem',
    color: '#fff',
  },
  empty: {
    color: '#888',
    textAlign: 'center',
    padding: '2rem',
  },
  list: {
    maxHeight: '400px',
    overflowY: 'auto',
  },
  action: {
    padding: '0.75rem',
    borderBottom: '1px solid #2a2a4e',
  },
  actionHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    marginBottom: '0.25rem',
  },
  skill: {
    fontWeight: 'bold',
    textTransform: 'capitalize',
    color: '#fff',
  },
  status: {
    fontSize: '0.8rem',
    fontWeight: 'bold',
  },
  actionBody: {
    display: 'flex',
    justifyContent: 'space-between',
    color: '#aaa',
    fontSize: '0.9rem',
  },
  actionType: {
    color: '#888',
  },
  profit: {
    color: '#00ff88',
    fontFamily: 'monospace',
  },
  error: {
    color: '#ff4444',
    fontSize: '0.8rem',
    marginTop: '0.25rem',
  },
  time: {
    color: '#666',
    fontSize: '0.75rem',
    marginTop: '0.25rem',
  },
};

export default ActionLog;
