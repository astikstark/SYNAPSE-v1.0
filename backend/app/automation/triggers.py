from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TriggerType(str, Enum):
    MANUAL = "manual"
    CRON = "cron"
    WEBHOOK = "webhook"
    APP_EVENT = "app_event"
    FILESYSTEM = "filesystem"
    USER_CONDITION = "user_condition"
    SYSTEM_EVENT = "system_event"


@dataclass
class TriggerEvent:
    trigger_type: TriggerType
    source: str
    payload: dict[str, Any] = field(default_factory=dict)


def matches_trigger(trigger_type: str, trigger_config: dict[str, Any], event: TriggerEvent) -> bool:
    if trigger_type != event.trigger_type.value:
        return False
    expected_source = trigger_config.get("source")
    if expected_source and expected_source != event.source:
        return False
    required_ext = trigger_config.get("extension")
    if required_ext and not str(event.payload.get("path", "")).lower().endswith(str(required_ext).lower()):
        return False
    return True
