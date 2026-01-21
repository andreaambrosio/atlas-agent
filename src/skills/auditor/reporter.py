"""Bug bounty reporter for submitting findings."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings
from src.skills.auditor.analyzer import AuditReport, Severity, Vulnerability

logger = structlog.get_logger()


class SubmissionStatus(Enum):
    """Status of a bounty submission."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    PAID = "paid"


@dataclass
class BountySubmission:
    """A bug bounty submission."""

    id: str
    platform: str
    contract_address: str
    vulnerability: Vulnerability
    report: str
    status: SubmissionStatus = SubmissionStatus.DRAFT
    submission_url: str | None = None
    reward: float | None = None
    submitted_at: datetime | None = None
    updated_at: datetime = field(default_factory=datetime.utcnow)


class BountyReporter:
    """Handles bug bounty report submission."""

    PLATFORMS = {
        "immunefi": {
            "name": "Immunefi",
            "base_url": "https://immunefi.com",
            "api_url": "https://api.immunefi.com",
        },
        "code4rena": {
            "name": "Code4rena",
            "base_url": "https://code4rena.com",
            "api_url": "https://api.code4rena.com",
        },
        "sherlock": {
            "name": "Sherlock",
            "base_url": "https://sherlock.xyz",
            "api_url": "https://api.sherlock.xyz",
        },
    }

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._http_client = httpx.AsyncClient(timeout=30)
        self._submissions: dict[str, BountySubmission] = {}

    async def close(self) -> None:
        """Close HTTP client."""
        await self._http_client.aclose()

    def format_finding(
        self,
        vulnerability: Vulnerability,
        contract_address: str,
        contract_name: str | None = None,
    ) -> str:
        """Format a vulnerability finding for submission."""
        report_parts = [
            "# Bug Report",
            "",
            "## Target",
            f"- **Contract**: {contract_name or 'Unknown'}",
            f"- **Address**: {contract_address}",
            "",
            "## Vulnerability Details",
            f"- **Type**: {vulnerability.type.value.replace('_', ' ').title()}",
            f"- **Severity**: {vulnerability.severity.value.upper()}",
            f"- **Location**: {vulnerability.location}",
            "",
            "## Description",
            vulnerability.description,
            "",
            "## Impact",
            self._get_impact_description(vulnerability),
            "",
            "## Proof of Concept",
            "```",
            "// POC code would go here",
            "// Demonstrating the vulnerability",
            "```",
            "",
            "## Recommendation",
            vulnerability.recommendation,
            "",
            "## References",
            self._get_references(vulnerability),
        ]

        return "\n".join(report_parts)

    def _get_impact_description(self, vulnerability: Vulnerability) -> str:
        """Generate impact description based on vulnerability type."""
        impacts = {
            "reentrancy": "An attacker could drain funds from the contract by exploiting the reentrancy vulnerability, potentially leading to complete loss of deposited assets.",
            "access_control": "Unauthorized users could gain access to privileged functions, potentially allowing them to steal funds or manipulate contract state.",
            "price_manipulation": "An attacker could manipulate prices to extract value from the protocol, affecting all users relying on accurate price data.",
            "flash_loan": "The contract is vulnerable to flash loan attacks, which could be used to manipulate state or drain funds in a single transaction.",
            "integer_overflow": "Integer overflow could lead to incorrect calculations, potentially allowing attackers to mint excess tokens or bypass checks.",
            "selfdestruct": "The contract could be destroyed, permanently locking or losing all funds stored within it.",
        }
        return impacts.get(
            vulnerability.type.value,
            "This vulnerability could lead to loss of funds or unauthorized access to contract functionality."
        )

    def _get_references(self, vulnerability: Vulnerability) -> str:
        """Get relevant references for the vulnerability type."""
        references = {
            "reentrancy": "- [SWC-107: Reentrancy](https://swcregistry.io/docs/SWC-107)\n- [Consensys: Reentrancy](https://consensys.github.io/smart-contract-best-practices/attacks/reentrancy/)",
            "access_control": "- [SWC-105: Unprotected Ether Withdrawal](https://swcregistry.io/docs/SWC-105)\n- [SWC-106: Unprotected SELFDESTRUCT](https://swcregistry.io/docs/SWC-106)",
            "tx_origin": "- [SWC-115: Authorization through tx.origin](https://swcregistry.io/docs/SWC-115)",
            "delegatecall": "- [SWC-112: Delegatecall to Untrusted Callee](https://swcregistry.io/docs/SWC-112)",
        }
        return references.get(
            vulnerability.type.value,
            "- [Smart Contract Weakness Classification (SWC)](https://swcregistry.io/)"
        )

    async def submit_finding(
        self,
        vulnerability: Vulnerability,
        contract_address: str,
        contract_name: str | None = None,
        platform: str = "immunefi",
    ) -> BountySubmission:
        """Submit a finding to a bug bounty platform."""
        import uuid

        submission_id = str(uuid.uuid4())

        report = self.format_finding(
            vulnerability=vulnerability,
            contract_address=contract_address,
            contract_name=contract_name,
        )

        submission = BountySubmission(
            id=submission_id,
            platform=platform,
            contract_address=contract_address,
            vulnerability=vulnerability,
            report=report,
        )

        # In production, this would actually submit to the platform API
        # For now, we'll simulate the submission
        logger.info(
            "submitting_finding",
            platform=platform,
            contract=contract_address,
            severity=vulnerability.severity.value,
        )

        # Simulate API submission
        # In reality, you'd need to authenticate and POST to the platform's API
        submission.status = SubmissionStatus.SUBMITTED
        submission.submitted_at = datetime.utcnow()

        self._submissions[submission_id] = submission

        logger.info(
            "finding_submitted",
            submission_id=submission_id,
            platform=platform,
        )

        return submission

    async def submit_report(
        self,
        report: AuditReport,
        platform: str = "immunefi",
        min_severity: Severity = Severity.MEDIUM,
    ) -> list[BountySubmission]:
        """Submit all findings from an audit report."""
        submissions = []

        # Filter vulnerabilities by minimum severity
        severity_order = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
        min_index = severity_order.index(min_severity)
        eligible_severities = severity_order[:min_index + 1]

        for vuln in report.vulnerabilities:
            if vuln.severity in eligible_severities:
                submission = await self.submit_finding(
                    vulnerability=vuln,
                    contract_address=report.contract_address,
                    contract_name=report.contract_name,
                    platform=platform,
                )
                submissions.append(submission)

        return submissions

    async def check_submission_status(
        self,
        submission_id: str,
    ) -> BountySubmission | None:
        """Check the status of a submission."""
        submission = self._submissions.get(submission_id)
        if not submission:
            return None

        # In production, this would query the platform API
        # For now, return the cached submission
        return submission

    async def get_all_submissions(
        self,
        platform: str | None = None,
        status: SubmissionStatus | None = None,
    ) -> list[BountySubmission]:
        """Get all submissions, optionally filtered."""
        submissions = list(self._submissions.values())

        if platform:
            submissions = [s for s in submissions if s.platform == platform]

        if status:
            submissions = [s for s in submissions if s.status == status]

        return submissions

    def get_stats(self) -> dict[str, Any]:
        """Get reporter statistics."""
        status_counts = {s.value: 0 for s in SubmissionStatus}
        for submission in self._submissions.values():
            status_counts[submission.status.value] += 1

        total_rewards = sum(
            s.reward or 0
            for s in self._submissions.values()
            if s.status == SubmissionStatus.PAID
        )

        return {
            "total_submissions": len(self._submissions),
            "status_counts": status_counts,
            "total_rewards": total_rewards,
            "platforms_used": list(set(s.platform for s in self._submissions.values())),
        }
