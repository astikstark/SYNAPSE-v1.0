from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import httpx
import psutil

from backend.app.core.config import get_settings


@dataclass
class MetricsTracker:
    """Tracks live API response latency, model inference timings, and latest local agent metrics."""

    api_latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=120))
    model_latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=120))
    latest_local_telemetry: dict[str, Any] | None = None
    latest_local_seen_ts: float = 0.0
    active_model_name: str = "qwen2.5:3b"
    active_model_provider: str = "ollama"

    def record_api_latency(self, ms: float) -> None:
        self.api_latencies_ms.append(round(ms, 2))

    def record_model_inference(self, provider: str, model: str, ms: float) -> None:
        self.active_model_provider = provider
        self.active_model_name = model
        self.model_latencies_ms.append(round(ms, 2))

    def update_local_telemetry(self, payload: dict[str, Any]) -> None:
        self.latest_local_telemetry = payload
        self.latest_local_seen_ts = time.time()

    @property
    def avg_api_latency_ms(self) -> float:
        if not self.api_latencies_ms:
            return 0.0
        return round(sum(self.api_latencies_ms) / len(self.api_latencies_ms), 2)

    @property
    def avg_model_latency_ms(self) -> float:
        if not self.model_latencies_ms:
            return 0.0
        return round(sum(self.model_latencies_ms) / len(self.model_latencies_ms), 2)


metrics_tracker = MetricsTracker()


async def fetch_live_system_metrics() -> dict[str, Any]:
    """Query Windows local_agent for real host metrics, falling back to real host psutil if unreachable."""
    settings = get_settings()
    local_agent_online = False
    telemetry: dict[str, Any] = {}

    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(
                f"{settings.local_agent_url}/metrics",
                headers={"X-Synapse-Agent-Token": settings.local_agent_token},
            )
            if resp.status_code == 200:
                telemetry = resp.json()
                local_agent_online = True
                metrics_tracker.update_local_telemetry(telemetry)
    except Exception:
        if metrics_tracker.latest_local_telemetry and (time.time() - metrics_tracker.latest_local_seen_ts) < 15.0:
            telemetry = dict(metrics_tracker.latest_local_telemetry)
            local_agent_online = True

    if not telemetry:
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        net = psutil.net_io_counters()
        telemetry = {
            "source": "backend_psutil",
            "local_agent_online": False,
            "cpu_percent": psutil.cpu_percent(interval=None),
            "gpu_percent": 0.0,
            "vram_percent": 0.0,
            "gpu_name": "Unavailable (local_agent offline)",
            "ram_percent": vm.percent,
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "disk_percent": disk.percent,
            "disk_used_gb": round(disk.used / (1024**3), 2),
            "disk_total_gb": round(disk.total / (1024**3), 2),
            "network_sent_mbps": round((net.bytes_sent * 8) / 1_000_000, 3),
            "network_recv_mbps": round((net.bytes_recv * 8) / 1_000_000, 3),
            "top_processes": [],
        }

    telemetry["local_agent_online"] = local_agent_online
    telemetry["api_latency_ms"] = metrics_tracker.avg_api_latency_ms
    telemetry["model_inference_ms"] = metrics_tracker.avg_model_latency_ms
    telemetry["active_model"] = metrics_tracker.active_model_name
    telemetry["active_provider"] = metrics_tracker.active_model_provider
    return telemetry
