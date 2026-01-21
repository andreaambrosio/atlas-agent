import React, { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';
import StatusCard from './components/StatusCard';
import WalletView from './components/WalletView';
import SkillsPanel from './components/SkillsPanel';
import EarningsChart from './components/EarningsChart';
import ActionLog from './components/ActionLog';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';

interface AgentStatus {
  status: string;
  wallet_address: string;
  skills: string[];
  action_count: number;
  memory_count: number;
}

function App() {
  const [agentStatus, setAgentStatus] = useState<AgentStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchStatus = async () => {
    try {
      const response = await fetch(`${API_URL}/api/v1/agent/status`);
      if (!response.ok) throw new Error('Failed to fetch status');
      const data = await response.json();
      setAgentStatus(data);
      setError(null);
    } catch (err) {
      setError('Failed to connect to agent');
    } finally {
      setLoading(false);
    }
  };

  const controlAgent = async (action: 'start' | 'stop' | 'pause' | 'resume') => {
    try {
      const response = await fetch(`${API_URL}/api/v1/agent/${action}`, {
        method: 'POST',
      });
      if (!response.ok) throw new Error(`Failed to ${action} agent`);
      fetchStatus();
    } catch (err) {
      setError(`Failed to ${action} agent`);
    }
  };

  return (
    <BrowserRouter>
      <div style={styles.container}>
        <header style={styles.header}>
          <h1 style={styles.title}>ATLAS Dashboard</h1>
          <nav style={styles.nav}>
            <Link to="/" style={styles.link}>Overview</Link>
            <Link to="/skills" style={styles.link}>Skills</Link>
            <Link to="/actions" style={styles.link}>Actions</Link>
          </nav>
        </header>

        <main style={styles.main}>
          {loading ? (
            <div style={styles.loading}>Loading...</div>
          ) : error ? (
            <div style={styles.error}>{error}</div>
          ) : (
            <Routes>
              <Route path="/" element={
                <div style={styles.grid}>
                  <StatusCard
                    status={agentStatus}
                    onControl={controlAgent}
                  />
                  <WalletView apiUrl={API_URL} />
                  <EarningsChart apiUrl={API_URL} />
                  <ActionLog apiUrl={API_URL} limit={10} />
                </div>
              } />
              <Route path="/skills" element={
                <SkillsPanel apiUrl={API_URL} />
              } />
              <Route path="/actions" element={
                <ActionLog apiUrl={API_URL} limit={50} />
              } />
            </Routes>
          )}
        </main>

        <footer style={styles.footer}>
          <p>ATLAS Agent v0.1.0</p>
        </footer>
      </div>
    </BrowserRouter>
  );
}

const styles: { [key: string]: React.CSSProperties } = {
  container: {
    minHeight: '100vh',
    display: 'flex',
    flexDirection: 'column',
  },
  header: {
    background: '#1a1a2e',
    padding: '1rem 2rem',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    borderBottom: '1px solid #2a2a4e',
  },
  title: {
    fontSize: '1.5rem',
    fontWeight: 'bold',
    color: '#00ff88',
  },
  nav: {
    display: 'flex',
    gap: '1.5rem',
  },
  link: {
    color: '#e0e0e0',
    textDecoration: 'none',
    fontSize: '0.9rem',
  },
  main: {
    flex: 1,
    padding: '2rem',
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
    gap: '1.5rem',
  },
  loading: {
    textAlign: 'center',
    padding: '2rem',
    color: '#888',
  },
  error: {
    textAlign: 'center',
    padding: '2rem',
    color: '#ff4444',
  },
  footer: {
    background: '#1a1a2e',
    padding: '1rem 2rem',
    textAlign: 'center',
    color: '#666',
    borderTop: '1px solid #2a2a4e',
  },
};

export default App;
