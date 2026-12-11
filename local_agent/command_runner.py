from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from enum import Enum
from typing import Any


class CommandRiskTier(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass
class CommandClassification:
    tier: CommandRiskTier
    reason: str
    requires_human_approval: bool


class CommandRunner:
    """Risk-tiered Windows command classifier and gated subprocess runner."""

    HIGH_RISK_PATTERNS = [
        re.compile(r"\b(del|erase|rmdir|rd|rm|remove-item|format|diskpart|shutdown|restart-computer|taskkill|takeown|icacls|net\s+user)\b", re.I),
        re.compile(r"\b(reg\s+(add|delete)|set-executionpolicy|sc\s+(delete|config)|invoke-expression|iex)\b", re.I),
        re.compile(r"(-encodedcommand|-enc\b|\|\s*(sh|bash|powershell|cmd))", re.I),
    ]
    MEDIUM_RISK_PATTERNS = [
        re.compile(r"\b(mkdir|new-item|copy|xcopy|move|pip\s+install|npm\s+install|git\s+(commit|push|checkout))\b", re.I),
    ]
    LOW_RISK_PREFIXES = (
        "dir",
        "ls",
        "whoami",
        "hostname",
        "get-date",
        "systeminfo",
        "python --version",
        "node --version",
        "git status",
        "echo ",
    )

    def classify(self, command: str) -> CommandClassification:
        cmd = command.strip()
        for pat in self.HIGH_RISK_PATTERNS:
            if pat.search(cmd):
                return CommandClassification(
                    tier=CommandRiskTier.HIGH,
                    reason="Destructive, administrative, or system-modifying command detected",
                    requires_human_approval=True,
                )
        for pat in self.MEDIUM_RISK_PATTERNS:
            if pat.search(cmd):
                return CommandClassification(
                    tier=CommandRiskTier.MEDIUM,
                    reason="Project modification or package operation detected",
                    requires_human_approval=True,
                )
        if cmd.lower().startswith(self.LOW_RISK_PREFIXES):
            return CommandClassification(
                tier=CommandRiskTier.LOW,
                reason="Read-only informational command",
                requires_human_approval=False,
            )
        return CommandClassification(
            tier=CommandRiskTier.MEDIUM,
            reason="Unclassified command defaults to MEDIUM approval policy",
            requires_human_approval=True,
        )

    def execute(
        self,
        command: str,
        approved: bool = False,
        allow_medium_auto: bool = False,
        timeout_seconds: int = 15,
    ) -> dict[str, Any]:
        classification = self.classify(command)

        if classification.tier == CommandRiskTier.HIGH and not approved:
            return {
                "ok": False,
                "blocked": True,
                "risk_tier": classification.tier.value,
                "requires_approval": True,
                "error": f"BLOCKED HIGH-risk command without explicit human approval: {classification.reason}",
            }

        if classification.tier == CommandRiskTier.MEDIUM and not (approved or allow_medium_auto):
            return {
                "ok": False,
                "blocked": True,
                "risk_tier": classification.tier.value,
                "requires_approval": True,
                "error": f"BLOCKED MEDIUM-risk command pending policy/human approval: {classification.reason}",
            }

        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            return {
                "ok": proc.returncode == 0,
                "blocked": False,
                "risk_tier": classification.tier.value,
                "exit_code": proc.returncode,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip(),
            }
        except subprocess.TimeoutExpired:
            return {"ok": False, "blocked": False, "risk_tier": classification.tier.value, "error": "Command timed out"}
        except Exception as exc:
            return {"ok": False, "blocked": False, "risk_tier": classification.tier.value, "error": str(exc)}


command_runner = CommandRunner()
