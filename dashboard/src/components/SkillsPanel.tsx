import React, { useEffect, useState } from 'react';

interface SkillsPanelProps {
  apiUrl: string;
}

interface Skill {
  name: string;
  description: string;
  initialized: boolean;
}

const SkillsPanel: React.FC<SkillsPanelProps> = ({ apiUrl }) => {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedSkill, setSelectedSkill] = useState<string | null>(null);
  const [skillActions, setSkillActions] = useState<string[]>([]);

  useEffect(() => {
    fetchSkills();
  }, []);

  const fetchSkills = async () => {
    try {
      const response = await fetch(`${apiUrl}/api/v1/skills`);
      if (!response.ok) throw new Error('Failed to fetch skills');
      const data = await response.json();
      setSkills(data.skills);
    } catch (err) {
      console.error('Failed to fetch skills:', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchSkillActions = async (skillName: string) => {
    try {
      const response = await fetch(`${apiUrl}/api/v1/skills/${skillName}/actions`);
      if (!response.ok) throw new Error('Failed to fetch actions');
      const data = await response.json();
      setSkillActions(data.actions);
      setSelectedSkill(skillName);
    } catch (err) {
      console.error('Failed to fetch actions:', err);
    }
  };

  const executeAction = async (skillName: string, action: string) => {
    try {
      const response = await fetch(`${apiUrl}/api/v1/skills/${skillName}/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, params: {} }),
      });
      if (!response.ok) throw new Error('Failed to execute action');
      const data = await response.json();
      alert(`Result: ${JSON.stringify(data.result, null, 2)}`);
    } catch (err) {
      alert(`Error: ${err}`);
    }
  };

  if (loading) {
    return <div style={styles.container}>Loading skills...</div>;
  }

  return (
    <div style={styles.container}>
      <h2 style={styles.title}>Skills</h2>

      <div style={styles.grid}>
        {skills.map((skill) => (
          <div
            key={skill.name}
            style={{
              ...styles.skillCard,
              borderColor: selectedSkill === skill.name ? '#00ff88' : '#2a2a4e',
            }}
            onClick={() => fetchSkillActions(skill.name)}
          >
            <div style={styles.skillHeader}>
              <span style={styles.skillName}>{skill.name}</span>
              <span style={{
                ...styles.status,
                color: skill.initialized ? '#00ff88' : '#888',
              }}>
                {skill.initialized ? 'Active' : 'Inactive'}
              </span>
            </div>
            <p style={styles.description}>{skill.description}</p>
          </div>
        ))}
      </div>

      {selectedSkill && skillActions.length > 0 && (
        <div style={styles.actionsPanel}>
          <h3 style={styles.actionsTitle}>
            Actions for {selectedSkill}
          </h3>
          <div style={styles.actionsList}>
            {skillActions.map((action) => (
              <button
                key={action}
                style={styles.actionBtn}
                onClick={() => executeAction(selectedSkill, action)}
              >
                {action}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

const styles: { [key: string]: React.CSSProperties } = {
  container: {
    padding: '1rem',
  },
  title: {
    fontSize: '1.5rem',
    marginBottom: '1.5rem',
    color: '#fff',
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
    gap: '1rem',
  },
  skillCard: {
    background: '#1a1a2e',
    borderRadius: '8px',
    padding: '1rem',
    border: '2px solid',
    cursor: 'pointer',
    transition: 'border-color 0.2s',
  },
  skillHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    marginBottom: '0.5rem',
  },
  skillName: {
    fontWeight: 'bold',
    color: '#fff',
    textTransform: 'capitalize',
  },
  status: {
    fontSize: '0.8rem',
  },
  description: {
    color: '#888',
    fontSize: '0.9rem',
  },
  actionsPanel: {
    marginTop: '2rem',
    background: '#1a1a2e',
    borderRadius: '8px',
    padding: '1.5rem',
    border: '1px solid #2a2a4e',
  },
  actionsTitle: {
    color: '#fff',
    marginBottom: '1rem',
  },
  actionsList: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '0.5rem',
  },
  actionBtn: {
    padding: '0.5rem 1rem',
    background: '#2a2a4e',
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
  },
};

export default SkillsPanel;
