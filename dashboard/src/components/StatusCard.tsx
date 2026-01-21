import React from 'react';

interface AgentStatus {
  status: string;
  wallet_address: string;
  skills: string[];
  action_count: number;
  memory_count: number;
}

interface StatusCardProps {
  status: AgentStatus | null;
  onControl: (action: 'start' | 'stop' | 'pause' | 'resume') => void;
}

const StatusCard: React.FC<StatusCardProps> = ({ status, onControl }) => {
  if (!status) return null;

  const getStatusColor = (s: string) => {
    switch (s) {
      case 'running': return '#00ff88';
      case 'paused': return '#ffaa00';
      case 'stopped': return '#ff4444';
      case 'error': return '#ff0000';
      default: return '#888';
    }
  };

  return (
    <div style={styles.card}>
      <h2 style={styles.title}>Agent Status</h2>

      <div style={styles.statusRow}>
        <span>Status:</span>
        <span style={{ ...styles.status, color: getStatusColor(status.status) }}>
          {status.status.toUpperCase()}
        </span>
      </div>

      <div style={styles.info}>
        <div style={styles.infoRow}>
          <span>Wallet:</span>
          <span style={styles.address}>
            {status.wallet_address.slice(0, 8)}...{status.wallet_address.slice(-6)}
          </span>
        </div>
        <div style={styles.infoRow}>
          <span>Skills:</span>
          <span>{status.skills.length}</span>
        </div>
        <div style={styles.infoRow}>
          <span>Actions:</span>
          <span>{status.action_count}</span>
        </div>
        <div style={styles.infoRow}>
          <span>Memories:</span>
          <span>{status.memory_count}</span>
        </div>
      </div>

      <div style={styles.controls}>
        {status.status === 'stopped' && (
          <button style={styles.btnStart} onClick={() => onControl('start')}>
            Start
          </button>
        )}
        {status.status === 'running' && (
          <>
            <button style={styles.btnPause} onClick={() => onControl('pause')}>
              Pause
            </button>
            <button style={styles.btnStop} onClick={() => onControl('stop')}>
              Stop
            </button>
          </>
        )}
        {status.status === 'paused' && (
          <>
            <button style={styles.btnStart} onClick={() => onControl('resume')}>
              Resume
            </button>
            <button style={styles.btnStop} onClick={() => onControl('stop')}>
              Stop
            </button>
          </>
        )}
      </div>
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
  statusRow: {
    display: 'flex',
    justifyContent: 'space-between',
    marginBottom: '1rem',
    padding: '0.5rem 0',
    borderBottom: '1px solid #2a2a4e',
  },
  status: {
    fontWeight: 'bold',
  },
  info: {
    marginBottom: '1rem',
  },
  infoRow: {
    display: 'flex',
    justifyContent: 'space-between',
    padding: '0.3rem 0',
    color: '#aaa',
  },
  address: {
    fontFamily: 'monospace',
    color: '#00ff88',
  },
  controls: {
    display: 'flex',
    gap: '0.5rem',
  },
  btnStart: {
    flex: 1,
    padding: '0.5rem',
    background: '#00ff88',
    color: '#000',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontWeight: 'bold',
  },
  btnPause: {
    flex: 1,
    padding: '0.5rem',
    background: '#ffaa00',
    color: '#000',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontWeight: 'bold',
  },
  btnStop: {
    flex: 1,
    padding: '0.5rem',
    background: '#ff4444',
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontWeight: 'bold',
  },
};

export default StatusCard;
