"""Tests for auditor skill."""

import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from src.skills.auditor import AuditorSkill, ContractScanner, ContractAnalyzer, BountyReporter
from src.skills.auditor.scanner import Contract
from src.skills.auditor.analyzer import AuditReport, Vulnerability, Severity, VulnerabilityType


class TestContractScanner:
    """Tests for ContractScanner class."""

    @pytest.fixture
    def scanner(self, test_settings):
        """Create a test scanner."""
        return ContractScanner(settings=test_settings)

    def test_supported_chains(self, scanner):
        """Test supported chains."""
        assert "ethereum" in scanner.ETHERSCAN_API_URLS
        assert "arbitrum" in scanner.ETHERSCAN_API_URLS
        assert "base" in scanner.ETHERSCAN_API_URLS

    def test_bounty_platforms(self, scanner):
        """Test bounty platforms."""
        assert "immunefi" in scanner.BOUNTY_PLATFORMS
        assert "code4rena" in scanner.BOUNTY_PLATFORMS

    @pytest.mark.asyncio
    async def test_fetch_new_contracts(self, scanner):
        """Test fetching new contracts with mocked response."""
        with patch.object(scanner, "_http_client") as mock_client:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "status": "1",
                "result": [
                    {"Address": "0x" + "1" * 40, "ContractName": "Test"},
                ]
            }
            mock_response.raise_for_status = MagicMock()
            mock_client.get = AsyncMock(return_value=mock_response)

            contracts = await scanner.fetch_new_contracts(chain="ethereum", limit=10)

            assert isinstance(contracts, list)

    def test_get_stats(self, scanner):
        """Test getting scanner stats."""
        stats = scanner.get_stats()

        assert "scanned_addresses" in stats
        assert "supported_chains" in stats


class TestContractAnalyzer:
    """Tests for ContractAnalyzer class."""

    @pytest.fixture
    def analyzer(self, mock_llm, test_settings):
        """Create a test analyzer."""
        return ContractAnalyzer(llm=mock_llm, settings=test_settings)

    @pytest.mark.asyncio
    async def test_analyze_contract(self, analyzer):
        """Test analyzing a contract."""
        contract = Contract(
            address="0x" + "1" * 40,
            chain="ethereum",
            name="TestContract",
            source_code="contract Test { function withdraw() external { msg.sender.call{value: 1}(''); } }",
        )

        report = await analyzer.analyze_contract(contract)

        assert isinstance(report, AuditReport)
        assert report.contract_address == contract.address

    @pytest.mark.asyncio
    async def test_static_analysis(self, analyzer):
        """Test static analysis."""
        source_code = """
        contract Vulnerable {
            function withdraw() external {
                msg.sender.call{value: address(this).balance}("");
            }

            function auth() external {
                require(tx.origin == owner);
            }
        }
        """

        vulns = await analyzer._static_analysis(source_code)

        assert isinstance(vulns, list)

    def test_format_report(self, analyzer):
        """Test formatting a report."""
        report = AuditReport(
            contract_address="0x" + "1" * 40,
            contract_name="Test",
            chain="ethereum",
            vulnerabilities=[
                Vulnerability(
                    type=VulnerabilityType.REENTRANCY,
                    severity=Severity.HIGH,
                    location="withdraw()",
                    description="Reentrancy vulnerability",
                    recommendation="Use ReentrancyGuard",
                )
            ],
            overall_risk=Severity.HIGH,
            summary="High risk contract",
        )

        formatted = analyzer.format_report(report)

        assert "Test" in formatted
        assert "Reentrancy" in formatted
        assert "HIGH" in formatted


class TestBountyReporter:
    """Tests for BountyReporter class."""

    @pytest.fixture
    def reporter(self, test_settings):
        """Create a test reporter."""
        return BountyReporter(settings=test_settings)

    def test_format_finding(self, reporter):
        """Test formatting a finding."""
        vuln = Vulnerability(
            type=VulnerabilityType.REENTRANCY,
            severity=Severity.HIGH,
            location="withdraw()",
            description="Reentrancy in withdraw function",
            recommendation="Use ReentrancyGuard",
        )

        report = reporter.format_finding(
            vulnerability=vuln,
            contract_address="0x" + "1" * 40,
            contract_name="Test",
        )

        assert "Reentrancy" in report
        assert "HIGH" in report

    def test_get_stats(self, reporter):
        """Test getting reporter stats."""
        stats = reporter.get_stats()

        assert "total_submissions" in stats
        assert "status_counts" in stats


class TestAuditorSkill:
    """Tests for AuditorSkill class."""

    @pytest.fixture
    def auditor(self, mock_wallet, mock_llm, test_settings):
        """Create a test auditor skill."""
        return AuditorSkill(
            wallet=mock_wallet,
            llm=mock_llm,
            settings=test_settings,
        )

    @pytest.mark.asyncio
    async def test_initialize(self, auditor):
        """Test skill initialization."""
        await auditor.initialize()
        assert auditor.is_initialized()

    @pytest.mark.asyncio
    async def test_get_available_actions(self, auditor):
        """Test getting available actions."""
        actions = await auditor.get_available_actions()

        assert "scan_new_contracts" in actions
        assert "analyze_contract" in actions
        assert "submit_finding" in actions

    @pytest.mark.asyncio
    async def test_get_context(self, auditor):
        """Test getting skill context."""
        context = await auditor.get_context()

        assert context is not None
        assert "Auditor Status" in context
