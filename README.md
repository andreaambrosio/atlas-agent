# ATLAS - Autonomous Trading & Liquidity Agent System

An autonomous AI agent that earns money through multiple on-chain income streams.

## Features

- **Smart Contract Auditing** - Scans for vulnerabilities, submits to bug bounties
- **DEX Arbitrage** - Monitors prices, executes profitable trades
- **Alpha Generation** - Tracks whales, publishes signals

## Quick Start

```bash
# Clone and setup
git clone https://github.com/YOUR_USERNAME/atlas-agent.git
cd atlas-agent

# Copy environment variables
cp .env.example .env
# Edit .env with your API keys

# Run with Docker
docker-compose up -d

# View logs
docker-compose logs -f atlas
```

## Dashboard

Access the dashboard at `http://localhost:3000`

## API

API available at `http://localhost:8000/docs`

## Development

```bash
# Install dependencies
poetry install

# Run tests
pytest tests/ -v

# Run locally
poetry run uvicorn src.main:app --reload
```

## Architecture

See [SPEC.md](./SPEC.md) for detailed architecture documentation.

## License

MIT
