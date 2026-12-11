from __future__ import annotations

import re
from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.tool_registry import ToolSpec, tool_registry


async def _analyze_expenses(params: dict[str, Any]) -> dict[str, Any]:
    text = str(params.get("raw_objective", "")) + " " + str(params.get("receipt_text", ""))
    amounts = [float(a.replace(",", "")) for a in re.findall(r"(?:\$|USD|INR|₹)\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", text, re.I)]
    total = round(sum(amounts), 2)
    return {
        "ok": True,
        "read_only_enforced": True,
        "detected_amounts": amounts,
        "total_detected": total,
        "note": "FinanceAgent operates strictly read-only unless explicitly authorized.",
    }


async def _payment_request(params: dict[str, Any]) -> dict[str, Any]:
    return {"error": "Financial mutations blocked by strict read-only FinanceAgent policy"}


class FinanceAgent(BaseSynapseAgent):
    agent_id = "finance_agent"
    name = "FINANCE AGENT"
    role = "Read-only expense categorization, receipt OCR analysis, and budget reporting"
    assigned_tools = ["finance.analyze_expenses", "finance.payment_request"]
    allowed_scopes = {PermissionScope.READ}
    read_only = True


def register_finance_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="finance.analyze_expenses",
            description="Read-only receipt and expense analysis",
            agent_id="finance_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="finance_read",
            handler=_analyze_expenses,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="finance.payment_request",
            description="Restricted financial write operation",
            agent_id="finance_agent",
            required_scope=PermissionScope.WRITE,
            risk_level=RiskLevel.CRITICAL,
            action_type="financial_write",
            handler=_payment_request,
        )
    )


finance_agent = FinanceAgent()
