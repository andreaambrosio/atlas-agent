# ATLAS: Autonomous Trading & Liquidity Agent System

## Overview

ATLAS is an autonomous AI agent that earns money through multiple on-chain income streams. It owns its own wallet, makes independent decisions, and compounds its earnings.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         ATLAS CORE                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │   Wallet    │  │   Memory    │  │  Scheduler  │             │
│  │   Manager   │  │   (Vector)  │  │   (Cron)    │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
│                                                                  │
│  ┌─────────────────────────────────────────────────┐           │
│  │              SKILL MODULES                       │           │
│  ├─────────────┬─────────────┬─────────────────────┤           │
│  │  Auditor    │  Arbitrage  │  Alpha Generator    │           │
│  │  Skill      │  Skill      │  Skill              │           │
│  └─────────────┴─────────────┴─────────────────────┘           │
│                                                                  │
│  ┌─────────────────────────────────────────────────┐           │
│  │              API & DASHBOARD                     │           │
│  └─────────────────────────────────────────────────┘           │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## Tech Stack

- **Language**: Python 3.11+
- **Framework**: FastAPI + WebSockets
- **Database**: PostgreSQL + Redis
- **Vector Store**: ChromaDB (local, no external dependency)
- **Blockchain**: web3.py, eth-account
- **Task Queue**: Celery with Redis
- **AI**: OpenAI API (or Anthropic)
- **Containerization**: Docker + Docker Compose

## Project Structure

```
autonomous-agent/
├── SPEC.md
├── README.md
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
├── .env.example
├── alembic/                    # Database migrations
│   └── versions/
├── src/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app entry
│   ├── config.py               # Settings & env vars
│   ├── core/
│   │   ├── __init__.py
│   │   ├── agent.py            # Main agent orchestrator
│   │   ├── wallet.py           # Wallet management
│   │   ├── memory.py           # Vector memory system
│   │   ├── scheduler.py        # Task scheduling
│   │   └── llm.py              # LLM interface
│   ├── skills/
│   │   ├── __init__.py
│   │   ├── base.py             # Base skill class
│   │   ├── auditor/
│   │   │   ├── __init__.py
│   │   │   ├── scanner.py      # Contract scanner
│   │   │   ├── analyzer.py     # Vulnerability analysis
│   │   │   └── reporter.py     # Bug bounty submission
│   │   ├── arbitrage/
│   │   │   ├── __init__.py
│   │   │   ├── price_feed.py   # DEX price monitoring
│   │   │   ├── detector.py     # Opportunity detection
│   │   │   └── executor.py     # Trade execution
│   │   └── alpha/
│   │       ├── __init__.py
│   │       ├── monitors.py     # On-chain monitors
│   │       ├── signals.py      # Signal generation
│   │       └── publisher.py    # Telegram/Twitter publishing
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── agent.py        # Agent control endpoints
│   │   │   ├── skills.py       # Skill management
│   │   │   ├── wallet.py       # Wallet endpoints
│   │   │   └── metrics.py      # Stats & metrics
│   │   └── websocket.py        # Real-time updates
│   ├── models/
│   │   ├── __init__.py
│   │   ├── database.py         # SQLAlchemy models
│   │   └── schemas.py          # Pydantic schemas
│   └── utils/
│       ├── __init__.py
│       ├── blockchain.py       # Web3 utilities
│       ├── notifications.py    # Telegram/Discord alerts
│       └── logging.py          # Structured logging
├── dashboard/                   # React dashboard
│   ├── package.json
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   └── pages/
│   └── public/
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_core/
    ├── test_skills/
    └── test_api/
```

## Detailed Component Specifications

### 1. Core Agent (`src/core/agent.py`)

The central orchestrator that:
- Initializes all skills
- Manages the agent's decision loop
- Coordinates between skills
- Handles errors and recovery

```python
class AtlasAgent:
    """Main agent orchestrator."""

    async def run(self):
        """Main agent loop - runs continuously."""
        pass

    async def execute_skill(self, skill_name: str, params: dict):
        """Execute a specific skill with parameters."""
        pass

    async def decide_next_action(self) -> Action:
        """Use LLM to decide what to do next based on current state."""
        pass

    async def report_earnings(self) -> EarningsReport:
        """Generate earnings report."""
        pass
```

### 2. Wallet Manager (`src/core/wallet.py`)

Secure wallet management:
- Generate or import wallet
- Sign transactions
- Track balances across chains
- Multi-chain support (Ethereum, Base, Arbitrum)

```python
class WalletManager:
    """Manages agent's crypto wallet."""

    def __init__(self, private_key: str | None = None):
        """Initialize with existing key or generate new."""
        pass

    async def get_balance(self, chain: str = "ethereum") -> Decimal:
        """Get native token balance."""
        pass

    async def get_token_balance(self, token: str, chain: str) -> Decimal:
        """Get ERC20 token balance."""
        pass

    async def send_transaction(self, tx: Transaction) -> TxReceipt:
        """Sign and send transaction."""
        pass

    async def swap(self, from_token: str, to_token: str, amount: Decimal, chain: str) -> TxReceipt:
        """Execute swap via DEX aggregator (1inch/0x)."""
        pass
```

### 3. Memory System (`src/core/memory.py`)

Long-term memory using vector embeddings:
- Store past actions and outcomes
- Learn from successes and failures
- Retrieve relevant context for decisions

```python
class AgentMemory:
    """Vector-based long-term memory."""

    async def store(self, content: str, metadata: dict):
        """Store a memory with metadata."""
        pass

    async def recall(self, query: str, k: int = 5) -> list[Memory]:
        """Retrieve relevant memories."""
        pass

    async def store_action_result(self, action: Action, result: ActionResult):
        """Store action and its outcome for learning."""
        pass
```

### 4. Auditor Skill (`src/skills/auditor/`)

Finds vulnerabilities in smart contracts:

**Scanner** (`scanner.py`):
- Fetch newly deployed contracts from Etherscan
- Filter for contracts with bounties (Immunefi, Code4rena)
- Queue for analysis

**Analyzer** (`analyzer.py`):
- Decompile bytecode if source unavailable
- Use LLM to analyze for common vulnerabilities:
  - Reentrancy
  - Integer overflow/underflow
  - Access control issues
  - Flash loan attacks
  - Price manipulation
- Severity scoring

**Reporter** (`reporter.py`):
- Format findings into proper bug reports
- Submit to appropriate bounty platform
- Track submission status

```python
class AuditorSkill(BaseSkill):
    """Smart contract auditing skill."""

    async def scan_new_contracts(self) -> list[Contract]:
        """Find new contracts to audit."""
        pass

    async def analyze_contract(self, contract: Contract) -> AuditReport:
        """Analyze contract for vulnerabilities."""
        pass

    async def submit_finding(self, finding: Finding) -> Submission:
        """Submit to bug bounty platform."""
        pass
```

### 5. Arbitrage Skill (`src/skills/arbitrage/`)

Finds and executes arbitrage opportunities:

**Price Feed** (`price_feed.py`):
- Connect to DEX subgraphs (Uniswap, Sushiswap, Curve)
- Real-time price monitoring via WebSocket
- Support multiple chains

**Detector** (`detector.py`):
- Compare prices across DEXs
- Calculate profit after gas
- Filter for profitable opportunities

**Executor** (`executor.py`):
- Build optimal swap route
- Use Flashbots to avoid frontrunning
- Execute atomic arbitrage

```python
class ArbitrageSkill(BaseSkill):
    """DEX arbitrage skill."""

    async def monitor_prices(self):
        """Continuously monitor DEX prices."""
        pass

    async def find_opportunities(self) -> list[ArbOpportunity]:
        """Find profitable arbitrage opportunities."""
        pass

    async def execute_arb(self, opportunity: ArbOpportunity) -> ArbResult:
        """Execute arbitrage trade."""
        pass
```

### 6. Alpha Generator Skill (`src/skills/alpha/`)

Generates and monetizes on-chain alpha:

**Monitors** (`monitors.py`):
- Whale wallet tracking
- New token deployments
- Large liquidity movements
- Smart money following

**Signals** (`signals.py`):
- Process raw data into actionable signals
- Score confidence levels
- Filter noise

**Publisher** (`publisher.py`):
- Post to Twitter/Telegram
- Manage paid subscriber list
- Handle subscriptions (crypto payments)

```python
class AlphaSkill(BaseSkill):
    """Alpha generation and publishing skill."""

    async def monitor_whales(self) -> list[WhaleMove]:
        """Track whale wallet activity."""
        pass

    async def generate_signal(self, data: OnChainData) -> Signal:
        """Generate trading signal from data."""
        pass

    async def publish(self, signal: Signal, channels: list[str]):
        """Publish signal to configured channels."""
        pass
```

### 7. API Endpoints (`src/api/`)

RESTful API for control and monitoring:

```
GET  /api/v1/agent/status          # Agent status
POST /api/v1/agent/start           # Start agent
POST /api/v1/agent/stop            # Stop agent

GET  /api/v1/wallet/balance        # Get balances
GET  /api/v1/wallet/transactions   # Transaction history

GET  /api/v1/skills                # List skills
POST /api/v1/skills/{name}/execute # Execute skill manually
GET  /api/v1/skills/{name}/status  # Skill status

GET  /api/v1/metrics/earnings      # Earnings report
GET  /api/v1/metrics/performance   # Performance metrics

WS   /api/v1/ws                    # Real-time updates
```

### 8. Dashboard (`dashboard/`)

React-based admin dashboard:
- Real-time agent status
- Wallet balances and P&L
- Skill performance metrics
- Action log
- Manual controls

Components:
- `StatusCard` - Agent status overview
- `WalletView` - Balances and transactions
- `SkillsPanel` - Skill status and controls
- `EarningsChart` - Revenue over time
- `ActionLog` - Recent agent actions

## Database Schema

```sql
-- Agent actions log
CREATE TABLE actions (
    id UUID PRIMARY KEY,
    skill VARCHAR(50) NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    params JSONB,
    result JSONB,
    profit DECIMAL(20, 8),
    gas_cost DECIMAL(20, 8),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Earnings tracking
CREATE TABLE earnings (
    id UUID PRIMARY KEY,
    skill VARCHAR(50) NOT NULL,
    amount DECIMAL(20, 8) NOT NULL,
    token VARCHAR(20) NOT NULL,
    chain VARCHAR(20) NOT NULL,
    tx_hash VARCHAR(66),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Monitored contracts
CREATE TABLE contracts (
    address VARCHAR(42) PRIMARY KEY,
    chain VARCHAR(20) NOT NULL,
    name VARCHAR(100),
    has_bounty BOOLEAN DEFAULT FALSE,
    bounty_platform VARCHAR(50),
    analyzed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Audit findings
CREATE TABLE findings (
    id UUID PRIMARY KEY,
    contract_address VARCHAR(42) REFERENCES contracts(address),
    severity VARCHAR(20) NOT NULL,
    vulnerability_type VARCHAR(50) NOT NULL,
    description TEXT,
    submitted BOOLEAN DEFAULT FALSE,
    submission_id VARCHAR(100),
    reward DECIMAL(20, 8),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Alpha signals
CREATE TABLE signals (
    id UUID PRIMARY KEY,
    signal_type VARCHAR(50) NOT NULL,
    data JSONB NOT NULL,
    confidence DECIMAL(3, 2),
    published BOOLEAN DEFAULT FALSE,
    published_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);
```

## Environment Variables

```bash
# .env.example

# Database
DATABASE_URL=postgresql://atlas:atlas@localhost:5432/atlas
REDIS_URL=redis://localhost:6379

# Blockchain RPCs
ETHEREUM_RPC_URL=https://eth-mainnet.g.alchemy.com/v2/YOUR_KEY
BASE_RPC_URL=https://mainnet.base.org
ARBITRUM_RPC_URL=https://arb1.arbitrum.io/rpc

# API Keys
ETHERSCAN_API_KEY=your_key
OPENAI_API_KEY=your_key
ALCHEMY_API_KEY=your_key

# Wallet (generate new or import)
WALLET_PRIVATE_KEY=  # Leave empty to generate new

# Telegram Bot
TELEGRAM_BOT_TOKEN=your_token
TELEGRAM_CHANNEL_ID=your_channel

# Twitter (optional)
TWITTER_API_KEY=
TWITTER_API_SECRET=
TWITTER_ACCESS_TOKEN=
TWITTER_ACCESS_SECRET=

# Flashbots
FLASHBOTS_SIGNING_KEY=

# Agent Config
AGENT_MIN_PROFIT_USD=10
AGENT_MAX_GAS_GWEI=50
AGENT_CHECK_INTERVAL_SECONDS=30
```

## Docker Configuration

**Dockerfile**:
```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install poetry && poetry install --no-dev

COPY src/ src/
COPY alembic/ alembic/

CMD ["poetry", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**docker-compose.yml**:
```yaml
version: '3.8'

services:
  atlas:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://atlas:atlas@postgres:5432/atlas
      - REDIS_URL=redis://redis:6379
    depends_on:
      - postgres
      - redis
    restart: unless-stopped

  celery:
    build: .
    command: poetry run celery -A src.core.scheduler worker -l info
    environment:
      - DATABASE_URL=postgresql://atlas:atlas@postgres:5432/atlas
      - REDIS_URL=redis://redis:6379
    depends_on:
      - postgres
      - redis
    restart: unless-stopped

  postgres:
    image: postgres:15
    environment:
      - POSTGRES_USER=atlas
      - POSTGRES_PASSWORD=atlas
      - POSTGRES_DB=atlas
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    restart: unless-stopped

  dashboard:
    build: ./dashboard
    ports:
      - "3000:3000"
    depends_on:
      - atlas
    restart: unless-stopped

volumes:
  postgres_data:
```

## Testing Requirements

All tests must pass before completion:

```bash
# Run all tests
pytest tests/ -v --cov=src --cov-report=term-missing

# Required coverage: >80%
```

Test categories:
1. **Unit tests**: All core modules, skills, utilities
2. **Integration tests**: API endpoints, database operations
3. **Mock tests**: Blockchain interactions (use mocked responses)

## Completion Criteria

The project is COMPLETE when:

1. [ ] All source files created per structure above
2. [ ] All classes and methods implemented (not stubs)
3. [ ] Docker Compose runs successfully (`docker-compose up`)
4. [ ] All API endpoints respond correctly
5. [ ] Tests pass with >80% coverage
6. [ ] Dashboard builds and displays agent status
7. [ ] Agent can:
    - [ ] Generate/import wallet and show balance
    - [ ] Scan for new contracts on Etherscan
    - [ ] Analyze a contract for vulnerabilities
    - [ ] Monitor DEX prices
    - [ ] Detect arbitrage opportunities (mocked)
    - [ ] Publish a signal to console/log
8. [ ] README.md with setup instructions
9. [ ] .env.example with all required variables

When ALL criteria are met, output: <promise>COMPLETE</promise>

## Notes for Development

- Use async/await throughout for performance
- Implement proper error handling and retries
- Log all actions for debugging
- Never log private keys or sensitive data
- Use type hints everywhere
- Follow PEP 8 style guide
- Keep functions small and testable
