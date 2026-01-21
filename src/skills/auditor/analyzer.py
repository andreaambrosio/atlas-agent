"""Contract analyzer for vulnerability detection."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import structlog

from src.config import Settings, get_settings
from src.core.llm import LLMInterface
from src.skills.auditor.scanner import Contract

logger = structlog.get_logger()


class Severity(Enum):
    """Vulnerability severity levels."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class VulnerabilityType(Enum):
    """Known vulnerability types."""

    REENTRANCY = "reentrancy"
    INTEGER_OVERFLOW = "integer_overflow"
    INTEGER_UNDERFLOW = "integer_underflow"
    ACCESS_CONTROL = "access_control"
    FLASH_LOAN = "flash_loan"
    PRICE_MANIPULATION = "price_manipulation"
    FRONT_RUNNING = "front_running"
    LOGIC_ERROR = "logic_error"
    DENIAL_OF_SERVICE = "denial_of_service"
    UNCHECKED_RETURN = "unchecked_return"
    TX_ORIGIN = "tx_origin"
    DELEGATECALL = "delegatecall"
    SELFDESTRUCT = "selfdestruct"
    OTHER = "other"


@dataclass
class Vulnerability:
    """A detected vulnerability."""

    type: VulnerabilityType
    severity: Severity
    location: str
    description: str
    recommendation: str
    confidence: float = 0.0
    code_snippet: str | None = None


@dataclass
class AuditReport:
    """Complete audit report for a contract."""

    contract_address: str
    contract_name: str | None
    chain: str
    vulnerabilities: list[Vulnerability] = field(default_factory=list)
    overall_risk: Severity = Severity.INFO
    summary: str = ""
    analyzed_at: datetime = field(default_factory=datetime.utcnow)
    llm_model: str | None = None

    @property
    def critical_count(self) -> int:
        return sum(1 for v in self.vulnerabilities if v.severity == Severity.CRITICAL)

    @property
    def high_count(self) -> int:
        return sum(1 for v in self.vulnerabilities if v.severity == Severity.HIGH)

    @property
    def medium_count(self) -> int:
        return sum(1 for v in self.vulnerabilities if v.severity == Severity.MEDIUM)

    @property
    def has_critical_issues(self) -> bool:
        return self.critical_count > 0 or self.high_count > 0


class ContractAnalyzer:
    """Analyzes smart contracts for vulnerabilities."""

    # Common vulnerability patterns (simple regex-like checks)
    VULNERABILITY_PATTERNS = {
        VulnerabilityType.REENTRANCY: [
            ".call{value:",
            ".call.value(",
            "external call before state update",
        ],
        VulnerabilityType.TX_ORIGIN: [
            "tx.origin",
        ],
        VulnerabilityType.SELFDESTRUCT: [
            "selfdestruct",
            "suicide(",
        ],
        VulnerabilityType.DELEGATECALL: [
            "delegatecall",
        ],
    }

    def __init__(
        self,
        llm: LLMInterface | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.llm = llm or LLMInterface(settings=self.settings)

    async def analyze_contract(self, contract: Contract) -> AuditReport:
        """Analyze a contract for vulnerabilities."""
        logger.info(
            "analyzing_contract",
            address=contract.address,
            name=contract.name,
        )

        report = AuditReport(
            contract_address=contract.address,
            contract_name=contract.name,
            chain=contract.chain,
        )

        if contract.source_code:
            # Run static analysis
            static_vulns = await self._static_analysis(contract.source_code)
            report.vulnerabilities.extend(static_vulns)

            # Run LLM analysis
            llm_vulns = await self._llm_analysis(contract)
            report.vulnerabilities.extend(llm_vulns)
            report.llm_model = self.settings.llm_model

        elif contract.bytecode:
            # Analyze bytecode (limited analysis)
            bytecode_vulns = await self._bytecode_analysis(contract.bytecode)
            report.vulnerabilities.extend(bytecode_vulns)

        # Calculate overall risk
        report.overall_risk = self._calculate_overall_risk(report.vulnerabilities)

        # Generate summary
        report.summary = self._generate_summary(report)

        logger.info(
            "analysis_complete",
            address=contract.address,
            vulnerabilities=len(report.vulnerabilities),
            risk=report.overall_risk.value,
        )

        return report

    async def _static_analysis(self, source_code: str) -> list[Vulnerability]:
        """Run static pattern-based analysis."""
        vulnerabilities = []

        for vuln_type, patterns in self.VULNERABILITY_PATTERNS.items():
            for pattern in patterns:
                if pattern.lower() in source_code.lower():
                    vulnerabilities.append(
                        Vulnerability(
                            type=vuln_type,
                            severity=self._get_default_severity(vuln_type),
                            location="Pattern detected in source",
                            description=f"Potential {vuln_type.value} vulnerability detected",
                            recommendation=self._get_recommendation(vuln_type),
                            confidence=0.6,
                        )
                    )
                    break  # One finding per type in static analysis

        return vulnerabilities

    async def _llm_analysis(self, contract: Contract) -> list[Vulnerability]:
        """Use LLM for deep analysis."""
        if not contract.source_code:
            return []

        try:
            result = await self.llm.analyze_contract(
                source_code=contract.source_code[:50000],  # Limit size
                contract_name=contract.name or "Unknown",
            )

            vulnerabilities = []
            for vuln_data in result.get("vulnerabilities", []):
                try:
                    vuln_type = VulnerabilityType(
                        vuln_data.get("type", "other").lower().replace(" ", "_")
                    )
                except ValueError:
                    vuln_type = VulnerabilityType.OTHER

                try:
                    severity = Severity(vuln_data.get("severity", "low").lower())
                except ValueError:
                    severity = Severity.LOW

                vulnerabilities.append(
                    Vulnerability(
                        type=vuln_type,
                        severity=severity,
                        location=vuln_data.get("location", "Unknown"),
                        description=vuln_data.get("description", ""),
                        recommendation=vuln_data.get("recommendation", ""),
                        confidence=0.8,
                    )
                )

            return vulnerabilities

        except Exception as e:
            logger.error("llm_analysis_error", error=str(e))
            return []

    async def _bytecode_analysis(self, bytecode: str) -> list[Vulnerability]:
        """Analyze bytecode for common patterns."""
        vulnerabilities = []

        # Check for SELFDESTRUCT opcode (0xff)
        if "ff" in bytecode.lower():
            vulnerabilities.append(
                Vulnerability(
                    type=VulnerabilityType.SELFDESTRUCT,
                    severity=Severity.HIGH,
                    location="Bytecode",
                    description="Contract contains SELFDESTRUCT opcode",
                    recommendation="Verify selfdestruct is properly protected",
                    confidence=0.5,
                )
            )

        # Check for DELEGATECALL opcode (0xf4)
        if "f4" in bytecode.lower():
            vulnerabilities.append(
                Vulnerability(
                    type=VulnerabilityType.DELEGATECALL,
                    severity=Severity.MEDIUM,
                    location="Bytecode",
                    description="Contract uses DELEGATECALL",
                    recommendation="Verify delegatecall targets are trusted",
                    confidence=0.5,
                )
            )

        return vulnerabilities

    def _get_default_severity(self, vuln_type: VulnerabilityType) -> Severity:
        """Get default severity for a vulnerability type."""
        severity_map = {
            VulnerabilityType.REENTRANCY: Severity.HIGH,
            VulnerabilityType.INTEGER_OVERFLOW: Severity.MEDIUM,
            VulnerabilityType.INTEGER_UNDERFLOW: Severity.MEDIUM,
            VulnerabilityType.ACCESS_CONTROL: Severity.HIGH,
            VulnerabilityType.FLASH_LOAN: Severity.HIGH,
            VulnerabilityType.PRICE_MANIPULATION: Severity.HIGH,
            VulnerabilityType.FRONT_RUNNING: Severity.MEDIUM,
            VulnerabilityType.LOGIC_ERROR: Severity.MEDIUM,
            VulnerabilityType.DENIAL_OF_SERVICE: Severity.MEDIUM,
            VulnerabilityType.UNCHECKED_RETURN: Severity.LOW,
            VulnerabilityType.TX_ORIGIN: Severity.MEDIUM,
            VulnerabilityType.DELEGATECALL: Severity.MEDIUM,
            VulnerabilityType.SELFDESTRUCT: Severity.HIGH,
            VulnerabilityType.OTHER: Severity.LOW,
        }
        return severity_map.get(vuln_type, Severity.LOW)

    def _get_recommendation(self, vuln_type: VulnerabilityType) -> str:
        """Get recommendation for a vulnerability type."""
        recommendations = {
            VulnerabilityType.REENTRANCY: "Use checks-effects-interactions pattern or ReentrancyGuard",
            VulnerabilityType.INTEGER_OVERFLOW: "Use SafeMath or Solidity 0.8+ built-in overflow checks",
            VulnerabilityType.INTEGER_UNDERFLOW: "Use SafeMath or Solidity 0.8+ built-in underflow checks",
            VulnerabilityType.ACCESS_CONTROL: "Implement proper access control with modifiers",
            VulnerabilityType.FLASH_LOAN: "Add flash loan protections or reentrancy guards",
            VulnerabilityType.PRICE_MANIPULATION: "Use TWAP oracles or multiple price sources",
            VulnerabilityType.FRONT_RUNNING: "Use commit-reveal scheme or private mempools",
            VulnerabilityType.TX_ORIGIN: "Use msg.sender instead of tx.origin for authentication",
            VulnerabilityType.DELEGATECALL: "Ensure delegatecall targets are trusted and immutable",
            VulnerabilityType.SELFDESTRUCT: "Remove selfdestruct or add proper access controls",
        }
        return recommendations.get(vuln_type, "Review and fix the vulnerability")

    def _calculate_overall_risk(self, vulnerabilities: list[Vulnerability]) -> Severity:
        """Calculate overall risk based on vulnerabilities."""
        if any(v.severity == Severity.CRITICAL for v in vulnerabilities):
            return Severity.CRITICAL
        if any(v.severity == Severity.HIGH for v in vulnerabilities):
            return Severity.HIGH
        if any(v.severity == Severity.MEDIUM for v in vulnerabilities):
            return Severity.MEDIUM
        if any(v.severity == Severity.LOW for v in vulnerabilities):
            return Severity.LOW
        return Severity.INFO

    def _generate_summary(self, report: AuditReport) -> str:
        """Generate a summary for the report."""
        if not report.vulnerabilities:
            return "No vulnerabilities detected in the analyzed contract."

        parts = [
            f"Found {len(report.vulnerabilities)} potential vulnerabilities.",
            f"Critical: {report.critical_count}, High: {report.high_count}, Medium: {report.medium_count}.",
            f"Overall risk level: {report.overall_risk.value.upper()}.",
        ]

        if report.has_critical_issues:
            parts.append("Immediate attention required for critical/high severity issues.")

        return " ".join(parts)

    def format_report(self, report: AuditReport) -> str:
        """Format report as human-readable text."""
        lines = [
            f"# Audit Report: {report.contract_name or 'Unknown Contract'}",
            f"Address: {report.contract_address}",
            f"Chain: {report.chain}",
            f"Analyzed: {report.analyzed_at.isoformat()}",
            "",
            f"## Summary",
            report.summary,
            "",
            f"## Overall Risk: {report.overall_risk.value.upper()}",
            "",
        ]

        if report.vulnerabilities:
            lines.append("## Vulnerabilities")
            lines.append("")

            for i, vuln in enumerate(report.vulnerabilities, 1):
                lines.extend([
                    f"### {i}. {vuln.type.value.replace('_', ' ').title()}",
                    f"- **Severity**: {vuln.severity.value.upper()}",
                    f"- **Location**: {vuln.location}",
                    f"- **Description**: {vuln.description}",
                    f"- **Recommendation**: {vuln.recommendation}",
                    "",
                ])

        return "\n".join(lines)
