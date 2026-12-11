from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def parse_cron_due(cron_expr: str, now: datetime | None = None) -> bool:
    """Evaluate basic 5-field cron expressions (minute hour day month weekday)."""
    now = now or datetime.now(timezone.utc)
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        return False
    checks = [
        (parts[0], now.minute),
        (parts[1], now.hour),
        (parts[2], now.day),
        (parts[3], now.month),
        (parts[4], now.weekday()),
    ]
    for field_expr, value in checks:
        if field_expr == "*":
            continue
        if field_expr.startswith("*/"):
            try:
                step = int(field_expr[2:])
                if step <= 0 or value % step != 0:
                    return False
            except ValueError:
                return False
        else:
            try:
                allowed = {int(x) for x in field_expr.split(",")}
                if value not in allowed:
                    return False
            except ValueError:
                return False
    return True


def summarize_schedule(workflows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": wf.get("id"),
            "name": wf.get("name"),
            "trigger_type": wf.get("trigger_type"),
            "enabled": wf.get("enabled", True),
            "last_status": wf.get("last_status"),
        }
        for wf in workflows
        if wf.get("enabled", True)
    ]
