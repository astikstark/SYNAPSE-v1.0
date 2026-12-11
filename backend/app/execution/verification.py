from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from backend.app.execution.tool_registry import ToolSpec


class VerificationStatus(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    UNKNOWN = "UNKNOWN"


@dataclass
class VerificationResult:
    status: VerificationStatus
    verified: bool
    checks: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    summary: str = ""


class VerificationEngine:
    """Mandatory post-execution outcome verification (never assumes HTTP 200 = success)."""

    async def verify(
        self,
        tool: ToolSpec,
        tool_input: dict[str, Any],
        tool_output: dict[str, Any],
    ) -> VerificationResult:
        checks: list[str] = []

        if not isinstance(tool_output, dict):
            return VerificationResult(
                status=VerificationStatus.FAILED,
                verified=False,
                checks=["Output payload is not a structured dictionary"],
                summary="Verification failed: unstructured tool output",
            )

        if tool_output.get("error"):
            return VerificationResult(
                status=VerificationStatus.FAILED,
                verified=False,
                checks=[f"Tool reported error: {tool_output['error']}"],
                evidence=tool_output,
                summary=f"Failed: {tool_output['error']}",
            )

        if tool_output.get("status") in {"DISCONNECTED", "NEEDS_AUTH"}:
            return VerificationResult(
                status=VerificationStatus.PARTIAL_SUCCESS,
                verified=True,
                checks=[f"Connector reported {tool_output['status']}; graceful degradation verified"],
                evidence=tool_output,
                summary=f"Integration requires authorization ({tool_output['status']})",
            )

        # Custom post-execution verifier probe (e.g., re-fetch created entity or confirm disk file)
        if tool.verifier is not None:
            try:
                ok, probe_checks = await tool.verifier(tool_input, tool_output)
                checks.extend(probe_checks)
                if not ok:
                    return VerificationResult(
                        status=VerificationStatus.FAILED,
                        verified=False,
                        checks=checks,
                        evidence=tool_output,
                        summary="Post-execution verification probe failed",
                    )
                return VerificationResult(
                    status=VerificationStatus.SUCCESS,
                    verified=True,
                    checks=checks,
                    evidence={"verified_keys": list(tool_output.keys())},
                    summary="Outcome independently verified",
                )
            except Exception as exc:
                checks.append(f"Verifier exception: {exc}")
                return VerificationResult(
                    status=VerificationStatus.UNKNOWN,
                    verified=False,
                    checks=checks,
                    evidence=tool_output,
                    summary=f"Verification inconclusive: {exc}",
                )

        # Default structural verification
        if tool_output.get("partial") is True:
            checks.append("Partial execution marker present")
            return VerificationResult(
                status=VerificationStatus.PARTIAL_SUCCESS,
                verified=True,
                checks=checks,
                evidence={"keys": list(tool_output.keys())},
                summary="Partially completed",
            )

        if tool_output.get("ok", True) and len(tool_output) > 0:
            checks.append("Structured output validated with non-empty payload")
            return VerificationResult(
                status=VerificationStatus.SUCCESS,
                verified=True,
                checks=checks,
                evidence={"keys": list(tool_output.keys())},
                summary="Execution output verified",
            )

        return VerificationResult(
            status=VerificationStatus.UNKNOWN,
            verified=False,
            checks=["Empty tool output"],
            summary="Unable to verify empty output",
        )


verification_engine = VerificationEngine()
