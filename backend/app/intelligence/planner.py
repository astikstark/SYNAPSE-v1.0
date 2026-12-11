from __future__ import annotations

from typing import Literal

from backend.app.intelligence.reasoning import ParsedObjective, nlu_engine
from backend.app.intelligence.task_decomposer import ExecutionDAG, task_decomposer


class ExecutionPlanner:
    """High-level planner combining NLU interpretation and DAG construction."""

    async def build_plan(
        self,
        objective: str,
        operating_mode: Literal["CLOUD", "LOCAL", "HYBRID"] | None = None,
        preferred_provider: str | None = None,
        preferred_model: str | None = None,
        use_llm: bool = True,
    ) -> tuple[ParsedObjective, ExecutionDAG, dict[str, str | float | bool | None]]:
        parsed, model_resp = await nlu_engine.parse_objective(
            objective=objective,
            operating_mode=operating_mode,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            use_llm=use_llm,
        )
        dag = task_decomposer.decompose(objective, parsed)
        model_info: dict[str, str | float | bool | None] = {
            "provider": model_resp.provider if model_resp else "deterministic-nlu",
            "model_name": model_resp.model_name if model_resp else "synapse-rule-nlu",
            "latency_ms": model_resp.latency_ms if model_resp else 0.0,
            "is_local": model_resp.is_local if model_resp else True,
        }
        return parsed, dag, model_info


execution_planner = ExecutionPlanner()
