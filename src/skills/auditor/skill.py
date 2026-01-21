"""Auditor skill for ATLAS agent."""

from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.llm import LLMInterface
from src.core.wallet import WalletManager
from src.skills.auditor.analyzer import AuditReport, ContractAnalyzer, Severity
from src.skills.auditor.reporter import BountyReporter, BountySubmission
from src.skills.auditor.scanner import Contract, ContractScanner
from src.skills.base import BaseSkill

logger = structlog.get_logger()


class AuditorSkill(BaseSkill):
    """Smart contract auditing skill."""

    name = "auditor"
    description = "Scans and audits smart contracts for vulnerabilities"

    def __init__(
        self,
        wallet: WalletManager | None = None,
        llm: LLMInterface | None = None,
        settings: Settings | None = None,
    ):
        super().__init__(wallet=wallet, llm=llm, settings=settings)
        self.scanner = ContractScanner(settings=self.settings)
        self.analyzer = ContractAnalyzer(llm=self.llm, settings=self.settings)
        self.reporter = BountyReporter(settings=self.settings)

        self._pending_contracts: list[Contract] = []
        self._audit_reports: list[AuditReport] = []

    async def initialize(self) -> None:
        """Initialize the auditor skill."""
        await super().initialize()
        logger.info("auditor_skill_initialized")

    async def cleanup(self) -> None:
        """Cleanup resources."""
        await self.scanner.close()
        await self.reporter.close()
        await super().cleanup()

    async def get_available_actions(self) -> list[str]:
        """Return available actions."""
        return [
            "scan_new_contracts",
            "analyze_contract",
            "submit_finding",
            "check_submissions",
        ]

    async def get_context(self) -> str | None:
        """Get current context for decision making."""
        pending_count = len(self._pending_contracts)
        report_count = len(self._audit_reports)

        high_severity_count = sum(
            1 for r in self._audit_reports if r.has_critical_issues
        )

        return f"""Auditor Status:
- Pending contracts to analyze: {pending_count}
- Completed audits: {report_count}
- High/Critical findings: {high_severity_count}
- Scanner stats: {self.scanner.get_stats()}
- Reporter stats: {self.reporter.get_stats()}"""

    async def scan_new_contracts(
        self,
        chains: list[str] | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Scan for new contracts to audit."""
        if chains is None:
            chains = ["ethereum"]

        contracts = await self.scanner.scan_new_contracts(
            chains=chains,
            limit_per_chain=limit,
        )

        # Add to pending queue
        self._pending_contracts.extend(contracts)

        logger.info(
            "contracts_scanned",
            count=len(contracts),
            chains=chains,
        )

        return {
            "contracts_found": len(contracts),
            "chains_scanned": chains,
            "pending_total": len(self._pending_contracts),
        }

    async def analyze_contract(
        self,
        address: str | None = None,
        chain: str = "ethereum",
    ) -> dict[str, Any]:
        """Analyze a specific contract or next in queue."""
        contract: Contract | None = None

        if address:
            # Analyze specific contract
            contract = Contract(address=address, chain=chain)
            contract = await self.scanner.enrich_contract(contract)
        elif self._pending_contracts:
            # Get next from queue
            contract = self._pending_contracts.pop(0)
            contract = await self.scanner.enrich_contract(contract)

        if not contract:
            return {"error": "No contract to analyze"}

        # Run analysis
        report = await self.analyzer.analyze_contract(contract)
        self._audit_reports.append(report)

        # Format result
        result = {
            "address": report.contract_address,
            "name": report.contract_name,
            "chain": report.chain,
            "risk": report.overall_risk.value,
            "vulnerabilities": len(report.vulnerabilities),
            "critical": report.critical_count,
            "high": report.high_count,
            "summary": report.summary,
        }

        if report.has_critical_issues:
            result["alert"] = "Critical/High severity issues found!"

        return result

    async def submit_finding(
        self,
        report_index: int = -1,
        platform: str = "immunefi",
        min_severity: str = "medium",
    ) -> dict[str, Any]:
        """Submit findings from an audit report."""
        if not self._audit_reports:
            return {"error": "No audit reports available"}

        try:
            report = self._audit_reports[report_index]
        except IndexError:
            return {"error": "Invalid report index"}

        severity = Severity(min_severity.lower())
        submissions = await self.reporter.submit_report(
            report=report,
            platform=platform,
            min_severity=severity,
        )

        return {
            "submissions": len(submissions),
            "platform": platform,
            "contract": report.contract_address,
            "submission_ids": [s.id for s in submissions],
        }

    async def check_submissions(
        self,
        platform: str | None = None,
    ) -> dict[str, Any]:
        """Check status of all submissions."""
        submissions = await self.reporter.get_all_submissions(platform=platform)

        return {
            "total": len(submissions),
            "submissions": [
                {
                    "id": s.id,
                    "platform": s.platform,
                    "status": s.status.value,
                    "severity": s.vulnerability.severity.value,
                    "reward": s.reward,
                }
                for s in submissions
            ],
            "stats": self.reporter.get_stats(),
        }

    def get_pending_contracts(self) -> list[Contract]:
        """Get pending contracts to analyze."""
        return self._pending_contracts.copy()

    def get_audit_reports(self) -> list[AuditReport]:
        """Get all audit reports."""
        return self._audit_reports.copy()

    def get_report(self, index: int = -1) -> AuditReport | None:
        """Get a specific audit report."""
        try:
            return self._audit_reports[index]
        except IndexError:
            return None

    def format_report(self, index: int = -1) -> str | None:
        """Get formatted report text."""
        report = self.get_report(index)
        if report:
            return self.analyzer.format_report(report)
        return None
