from __future__ import annotations

import uuid
from typing import Any


def compile_natural_language_workflow(name: str, natural_language_spec: str) -> dict[str, Any]:
    """Compile plain-English automation instructions into an editable React Flow DAG."""
    text = natural_language_spec.lower()

    trigger_type = "manual"
    trigger_label = "Manual Trigger"
    if any(k in text for k in ["every ", "daily", "morning", "cron", "hourly", "at "]):
        trigger_type = "cron"
        trigger_label = "Cron Schedule Trigger"
    elif any(k in text for k in ["file", "downloads", "folder", "saved", "watchdog"]):
        trigger_type = "filesystem"
        trigger_label = "Filesystem Watchdog Trigger"
    elif any(k in text for k in ["webhook", "http", "callback"]):
        trigger_type = "webhook"
        trigger_label = "Webhook Trigger"
    elif any(k in text for k in ["email", "slack", "github", "calendar"]):
        trigger_type = "app_event"
        trigger_label = "Application Event Trigger"
    elif any(k in text for k in ["cpu", "gpu", "ram", "disk", "system"]):
        trigger_type = "system_event"
        trigger_label = "System Telemetry Trigger"

    requires_approval = any(k in text for k in ["send", "email", "delete", "move", "post", "publish", "approve", "pay"])
    has_ai = any(k in text for k in ["summar", "analy", "extract", "classif", "draft", "research", "ai"])

    nodes: list[dict[str, Any]] = [
        {
            "id": "node-trigger",
            "type": "default",
            "position": {"x": 60, "y": 140},
            "data": {"label": trigger_label, "nodeType": "trigger", "config": {"trigger_type": trigger_type}},
        },
        {
            "id": "node-condition",
            "type": "default",
            "position": {"x": 280, "y": 140},
            "data": {"label": "Evaluate Guard & Condition", "nodeType": "condition", "config": {"check": "not_halted"}},
        },
    ]
    edges: list[dict[str, Any]] = [
        {"id": f"e-{uuid.uuid4().hex[:6]}", "source": "node-trigger", "target": "node-condition", "animated": True}
    ]
    last_id = "node-condition"
    x_pos = 500

    if has_ai:
        ai_id = "node-ai"
        nodes.append(
            {
                "id": ai_id,
                "type": "default",
                "position": {"x": x_pos, "y": 140},
                "data": {"label": "AI Reasoning & Synthesis", "nodeType": "ai_reasoning", "config": {"prompt": natural_language_spec}},
            }
        )
        edges.append({"id": f"e-{uuid.uuid4().hex[:6]}", "source": last_id, "target": ai_id, "animated": True})
        last_id = ai_id
        x_pos += 220

    if requires_approval:
        app_id = "node-approval"
        nodes.append(
            {
                "id": app_id,
                "type": "default",
                "position": {"x": x_pos, "y": 140},
                "data": {"label": "Human Approval Gate", "nodeType": "human_approval", "config": {"risk_level": "HIGH"}},
            }
        )
        edges.append({"id": f"e-{uuid.uuid4().hex[:6]}", "source": last_id, "target": app_id, "animated": True})
        last_id = app_id
        x_pos += 220

    op_id = "node-action"
    nodes.append(
        {
            "id": op_id,
            "type": "default",
            "position": {"x": x_pos, "y": 140},
            "data": {
                "label": f"Execute: {name[:28]}",
                "nodeType": "api_operation",
                "config": {"tool": "system.diagnostics" if "system" in text else "research.synthesize"},
            },
        }
    )
    edges.append({"id": f"e-{uuid.uuid4().hex[:6]}", "source": last_id, "target": op_id, "animated": True})
    x_pos += 220

    out_id = "node-output"
    nodes.append(
        {
            "id": out_id,
            "type": "default",
            "position": {"x": x_pos, "y": 140},
            "data": {"label": "Verify & Emit Result", "nodeType": "output", "config": {"verify": True}},
        }
    )
    edges.append({"id": f"e-{uuid.uuid4().hex[:6]}", "source": op_id, "target": out_id, "animated": True})

    # Error handling branch attached to operation node
    err_id = "node-error"
    nodes.append(
        {
            "id": err_id,
            "type": "default",
            "position": {"x": x_pos - 220, "y": 290},
            "data": {"label": "Error Handler & Alert", "nodeType": "error_handling", "config": {"notify": True}},
        }
    )
    edges.append(
        {
            "id": f"e-{uuid.uuid4().hex[:6]}",
            "source": op_id,
            "target": err_id,
            "label": "on_error",
            "style": {"stroke": "#FF455C", "strokeDasharray": "5 3"},
        }
    )

    return {
        "trigger_type": trigger_type,
        "nodes": nodes,
        "edges": edges,
    }
