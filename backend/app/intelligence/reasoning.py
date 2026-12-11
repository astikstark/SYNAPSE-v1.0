from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.core.permissions import RiskLevel
from backend.app.intelligence.model_router import ModelRequest, ModelResponse, model_router


class ParsedObjective(BaseModel):
    intent: str
    summary: str
    entities: dict[str, Any] = Field(default_factory=dict)
    required_tools: list[str] = Field(default_factory=list)
    target_agents: list[str] = Field(default_factory=lambda: ["research_agent"])
    risk_level: RiskLevel = RiskLevel.LOW
    privacy_sensitive: bool = False
    complexity: Literal["low", "medium", "high"] = "medium"
    output_format: str = "structured_markdown"


NLU_SYSTEM_PROMPT = """You are SYNAPSE's Structured NLU Parser.
Classify the user's objective into strict JSON matching:
{
  "intent": "string snake_case",
  "summary": "concise 1-sentence interpretation",
  "entities": {},
  "required_tools": ["tool_name"],
  "target_agents": ["communication_agent|calendar_agent|research_agent|development_agent|system_agent|memory_agent|finance_agent|security_agent"],
  "risk_level": "LOW|MEDIUM|HIGH|CRITICAL",
  "privacy_sensitive": true|false,
  "complexity": "low|medium|high",
  "output_format": "structured_markdown"
}
Return ONLY valid JSON."""


class NLUEngine:
    """Parses natural-language objectives into validated Pydantic NLU schemas."""

    async def parse_objective(
        self,
        objective: str,
        operating_mode: Literal["CLOUD", "LOCAL", "HYBRID"] | None = None,
        preferred_provider: str | None = None,
        preferred_model: str | None = None,
        use_llm: bool = True,
    ) -> tuple[ParsedObjective, ModelResponse | None]:
        heuristic = self._heuristic_parse(objective)
        if not use_llm:
            return heuristic, None

        try:
            resp = await model_router.generate(
                ModelRequest(
                    prompt=f"Parse this user objective into JSON:\n{objective}",
                    system_prompt=NLU_SYSTEM_PROMPT,
                    operating_mode=operating_mode,
                    preferred_provider=preferred_provider,
                    preferred_model=preferred_model,
                    complexity="low",
                    privacy_sensitive=heuristic.privacy_sensitive,
                    temperature=0.0,
                    max_tokens=500,
                )
            )
            extracted = self._extract_json(resp.text)
            if extracted:
                # Preserve heuristic risk floor and critical extracted entities/tools
                parsed = ParsedObjective.model_validate(extracted)
                if self._risk_rank(heuristic.risk_level) > self._risk_rank(parsed.risk_level):
                    parsed.risk_level = heuristic.risk_level
                if heuristic.intent == "launch_workspace":
                    parsed.intent = "launch_workspace"
                    parsed.target_agents = ["system_agent"]
                    parsed.required_tools = ["system.launch_application"]
                    parsed.entities = {**parsed.entities, **heuristic.entities}
                    parsed.risk_level = RiskLevel.LOW
                if not parsed.target_agents:
                    parsed.target_agents = heuristic.target_agents
                if not parsed.required_tools:
                    parsed.required_tools = heuristic.required_tools
                return parsed, resp
            return heuristic, resp
        except Exception:
            return heuristic, None

    @staticmethod
    def _risk_rank(level: RiskLevel) -> int:
        return {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2, RiskLevel.CRITICAL: 3}[level]

    @staticmethod
    def _extract_json(raw: str) -> dict[str, Any] | None:
        match = re.search(r"\{.*\}", raw, re.S)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _heuristic_parse(self, objective: str) -> ParsedObjective:
        text = objective.lower()
        agents: list[str] = []
        tools: list[str] = []
        risk = RiskLevel.LOW
        intent = "general_intelligence"
        privacy = False

        entities: dict[str, Any] = {"raw_length": len(objective)}

        if any(k in text for k in ["email", "gmail", "outlook", "slack", "discord", "message", "reply"]):
            if not re.match(r"^(?:open|launch|start)\s+(?:discord|slack|gmail|outlook)\b", text):
                agents.append("communication_agent")
                if any(k in text for k in ["send", "reply", "post", "broadcast"]):
                    tools.append("communication.send_message")
                    risk = RiskLevel.HIGH
                    intent = "send_communication"
                else:
                    tools.append("communication.triage_inbox")
                    intent = "summarize_communications"

        if any(k in text for k in ["calendar", "schedule", "meeting", "day", "agenda", "event", "slot"]):
            agents.append("calendar_agent")
            if any(k in text for k in ["create", "book", "schedule", "reschedule", "update", "cancel"]):
                tools.append("calendar.create_event")
                risk = max(risk, RiskLevel.MEDIUM, key=self._risk_rank)
                intent = "manage_calendar"
            else:
                tools.append("calendar.analyze_schedule")
                if intent == "general_intelligence":
                    intent = "analyze_day_schedule"

        is_app_launch = bool(re.match(r"^(?:please\s+)?(?:open|launch|start)\s+\S+", text)) or "focus mode" in text or "workspace" in text
        if is_app_launch or any(k in text for k in ["diagnostic", "cpu", "gpu", "ram", "system", "process", "disk", "file", "download", "run ", "delete", "organize"]):
            if "system_agent" not in agents:
                agents.append("system_agent")
            privacy = True
            if any(k in text for k in ["delete", "remove", "rm ", "kill", "registry", "admin"]):
                tools.append("system.run_command")
                risk = RiskLevel.HIGH
                intent = "system_high_risk_operation"
            elif any(k in text for k in ["organize", "move", "create folder"]):
                tools.append("system.organize_files")
                risk = RiskLevel.HIGH
                intent = "organize_local_files"
            elif is_app_launch:
                tools.append("system.launch_application")
                cleaned_app = re.sub(r"^(?:please\s+)?(?:open|launch|start)\s+(?:the\s+)?", "", objective.strip(), flags=re.I)
                cleaned_app = re.sub(r"\s+(?:app|application|program|desktop|please)$", "", cleaned_app, flags=re.I).strip()
                entities["app_name"] = cleaned_app or "vscode"
                intent = "launch_workspace"
            elif any(k in text for k in ["search", "document", "pdf", "docx", "file", "compare"]):
                tools.append("system.search_files")
                intent = "search_local_documents"
            else:
                tools.append("system.diagnostics")
                intent = "system_diagnostics"

        if any(k in text for k in ["github", "repo", "pull request", "pr", "issue", "commit", "code", "refactor"]):
            agents.append("development_agent")
            if any(k in text for k in ["create issue", "open pr", "commit", "push", "modify"]):
                tools.append("dev.create_issue")
                risk = max(risk, RiskLevel.MEDIUM, key=self._risk_rank)
            else:
                tools.append("dev.inspect_repo")
            if intent == "general_intelligence":
                intent = "software_engineering"

        if any(k in text for k in ["expense", "budget", "finance", "invoice", "receipt", "spend", "transfer", "payment"]):
            agents.append("finance_agent")
            privacy = True
            if any(k in text for k in ["pay", "transfer", "send money", "wire"]):
                tools.append("finance.payment_request")
                risk = RiskLevel.CRITICAL
            else:
                tools.append("finance.analyze_expenses")
            if intent == "general_intelligence":
                intent = "financial_analysis"

        if any(k in text for k in ["remember", "memory", "preference", "recall", "forget"]):
            agents.append("memory_agent")
            privacy = True
            tools.append("memory.retrieve")
            if intent == "general_intelligence":
                intent = "memory_operation"

        if any(k in text for k in ["security", "audit", "injection", "permission", "halt", "lockdown"]):
            agents.append("security_agent")
            tools.append("security.audit_status")
            if intent == "general_intelligence":
                intent = "security_assessment"

        if not agents or any(k in text for k in ["research", "compare", "analyse", "analyze", "summarize", "summarise", "explain", "search"]):
            if "research_agent" not in agents and (not agents or any(k in text for k in ["research", "compare", "web", "source"])):
                agents.append("research_agent")
                tools.append("research.synthesize")

        complexity: Literal["low", "medium", "high"] = "high" if len(agents) > 1 or len(objective) > 160 else ("medium" if len(objective) > 50 else "low")
        return ParsedObjective(
            intent=intent,
            summary=f"Execute '{intent}' using {', '.join(agents)}",
            entities=entities,
            required_tools=list(dict.fromkeys(tools)),
            target_agents=list(dict.fromkeys(agents)),
            risk_level=risk,
            privacy_sensitive=privacy,
            complexity=complexity,
        )


nlu_engine = NLUEngine()
