# ATLAS - Autonomous Trading & Liquidity Agent System

An autonomous AI agent that earns money through multiple on-chain income streams. ATLAS owns its own wallet, makes independent decisions, and compounds its earnings.

## Features

- **Smart Contract Auditing** - Scans for vulnerabilities in newly deployed contracts, submits to bug bounty platforms (Immunefi, Code4rena)
- **DEX Arbitrage** - Monitors prices across DEXs, detects and executes profitable arbitrage opportunities
- **Alpha Generation** - Tracks whale wallet activity, generates trading signals, publishes to Telegram/Twitter

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy, Celery
- **Database**: PostgreSQL + Redis
- **Blockchain**: web3.py, eth-account (Ethereum, Base, Arbitrum)
- **AI**: OpenAI/Anthropic for contract analysis and signal generation
- **Vector Store**: ChromaDB for agent memory
- **Frontend**: React + TypeScript
- **Containerization**: Docker + Docker Compose

## Quick Start

### With Docker (Recommended)

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/atlas-agent.git
cd atlas-agent

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your API keys (Etherscan, OpenAI, etc.)

# Run with Docker Compose
docker-compose up -d

# View logs
docker-compose logs -f atlas
```

### Local Development

```bash
# Install Poetry (if not installed)
curl -sSL https://install.python-poetry.org | python3 -

# Install dependencies
poetry install

# Set up environment
cp .env.example .env
# Edit .env with your configuration

# Run database (requires Docker)
docker-compose up -d postgres redis

# Run migrations
poetry run alembic upgrade head

# Start the API server
poetry run uvicorn src.main:app --reload

# In another terminal, start Celery worker
poetry run celery -A src.core.scheduler worker -l info
```

## Dashboard

Access the dashboard at `http://localhost:3000`

Features:
- Real-time agent status monitoring
- Wallet balances across chains
- Earnings and P&L tracking
- Skill controls and execution
- Action history log

## API

Interactive API documentation available at `http://localhost:8000/docs`

### Key Endpoints

```
GET  /api/v1/agent/status       - Agent status
POST /api/v1/agent/start        - Start agent
POST /api/v1/agent/stop         - Stop agent

GET  /api/v1/wallet/balance     - Wallet balances
GET  /api/v1/skills             - List skills
POST /api/v1/skills/{name}/execute - Execute skill action

GET  /api/v1/metrics/earnings   - Earnings report
WS   /api/v1/ws                 - Real-time updates
```

## Project Structure

```
autonomous-agent/
├── src/
│   ├── core/           # Core agent components
│   │   ├── agent.py    # Main orchestrator
│   │   ├── wallet.py   # Wallet management
│   │   ├── memory.py   # Vector memory
│   │   ├── scheduler.py # Task scheduling
│   │   └── llm.py      # LLM interface
│   ├── skills/         # Agent skills
│   │   ├── auditor/    # Contract auditing
│   │   ├── arbitrage/  # DEX arbitrage
│   │   └── alpha/      # Alpha generation
│   ├── api/            # FastAPI routes
│   ├── models/         # Database models
│   └── utils/          # Utilities
├── dashboard/          # React frontend
├── tests/              # Test suite
├── alembic/            # DB migrations
└── docker-compose.yml  # Container orchestration
```

## Testing

```bash
# Run all tests
poetry run pytest tests/ -v

# Run with coverage
poetry run pytest tests/ -v --cov=src --cov-report=term-missing

# Run specific test file
poetry run pytest tests/test_core/test_agent.py -v
```

## Configuration

Key environment variables (see `.env.example` for full list):

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection URL |
| `REDIS_URL` | Redis connection URL |
| `ETHEREUM_RPC_URL` | Ethereum RPC endpoint |
| `ETHERSCAN_API_KEY` | Etherscan API key |
| `OPENAI_API_KEY` | OpenAI API key |
| `WALLET_PRIVATE_KEY` | Agent wallet private key |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token for signals |

## Architecture

See [SPEC.md](./SPEC.md) for detailed architecture documentation.

## Security

- Never commit `.env` or private keys
- Agent wallet should have limited funds for testing
- Use Flashbots for MEV protection on mainnet
- Review all transactions before enabling auto-execution

## License

MIT
