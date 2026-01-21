"""Tests for API routes."""

import pytest
from fastapi.testclient import TestClient


class TestRootEndpoints:
    """Tests for root endpoints."""

    def test_root(self, test_client: TestClient):
        """Test root endpoint."""
        response = test_client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data

    def test_health(self, test_client: TestClient):
        """Test health endpoint."""
        response = test_client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "version" in data
        assert "uptime_seconds" in data

    def test_info(self, test_client: TestClient):
        """Test info endpoint."""
        response = test_client.get("/api/v1/info")

        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "endpoints" in data


class TestAgentRoutes:
    """Tests for agent routes."""

    def test_get_status(self, test_client: TestClient):
        """Test getting agent status."""
        response = test_client.get("/api/v1/agent/status")

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "wallet_address" in data

    def test_start_agent(self, test_client: TestClient):
        """Test starting agent."""
        response = test_client.post("/api/v1/agent/start")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "started"

    def test_stop_agent(self, test_client: TestClient):
        """Test stopping agent."""
        # First start
        test_client.post("/api/v1/agent/start")

        # Then stop
        response = test_client.post("/api/v1/agent/stop")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "stopped"

    def test_get_actions(self, test_client: TestClient):
        """Test getting agent actions."""
        response = test_client.get("/api/v1/agent/actions")

        assert response.status_code == 200
        data = response.json()
        assert "count" in data
        assert "actions" in data


class TestSkillRoutes:
    """Tests for skill routes."""

    def test_list_skills(self, test_client: TestClient):
        """Test listing skills."""
        response = test_client.get("/api/v1/skills")

        assert response.status_code == 200
        data = response.json()
        assert "skills" in data
        assert "count" in data


class TestWalletRoutes:
    """Tests for wallet routes."""

    def test_get_address(self, test_client: TestClient):
        """Test getting wallet address."""
        response = test_client.get("/api/v1/wallet/address")

        assert response.status_code == 200
        data = response.json()
        assert "address" in data
        assert data["address"].startswith("0x")


class TestMetricsRoutes:
    """Tests for metrics routes."""

    def test_get_earnings(self, test_client: TestClient):
        """Test getting earnings."""
        response = test_client.get("/api/v1/metrics/earnings")

        assert response.status_code == 200
        data = response.json()
        assert "total_usd" in data
        assert "net_profit_usd" in data

    def test_get_performance(self, test_client: TestClient):
        """Test getting performance metrics."""
        response = test_client.get("/api/v1/metrics/performance")

        assert response.status_code == 200
        data = response.json()
        assert "total_actions" in data
        assert "successful_actions" in data

    def test_get_summary(self, test_client: TestClient):
        """Test getting summary."""
        response = test_client.get("/api/v1/metrics/summary")

        assert response.status_code == 200
        data = response.json()
        assert "agent" in data
        assert "earnings" in data
