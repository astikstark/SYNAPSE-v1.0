from __future__ import annotations

import platform
import time
from typing import Any

import psutil


class SystemMonitor:
    """Collects real Windows host telemetry via psutil and pynvml (graceful CPU fallback)."""

    def __init__(self) -> None:
        self._last_net = psutil.net_io_counters()
        self._last_net_ts = time.time()
        self._nvml_ready = False
        self._init_nvml()
        # Prime cpu_percent baseline
        psutil.cpu_percent(interval=None)

    def _init_nvml(self) -> None:
        try:
            import pynvml

            pynvml.nvmlInit()
            self._nvml_ready = True
        except Exception:
            self._nvml_ready = False

    def _read_gpu(self) -> dict[str, Any]:
        if not self._nvml_ready:
            return {"gpu_percent": 0.0, "vram_percent": 0.0, "gpu_name": "CPU/Integrated Fallback", "vram_used_mb": 0.0, "vram_total_mb": 0.0}
        try:
            import pynvml

            count = pynvml.nvmlDeviceGetCount()
            if count == 0:
                return {"gpu_percent": 0.0, "vram_percent": 0.0, "gpu_name": "No Discrete GPU", "vram_used_mb": 0.0, "vram_total_mb": 0.0}
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            raw_name = pynvml.nvmlDeviceGetName(handle)
            name = raw_name.decode("utf-8") if isinstance(raw_name, bytes) else str(raw_name)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            vram_pct = round((mem.used / mem.total) * 100.0, 2) if mem.total else 0.0
            return {
                "gpu_percent": float(util.gpu),
                "vram_percent": vram_pct,
                "gpu_name": name,
                "vram_used_mb": round(mem.used / (1024**2), 1),
                "vram_total_mb": round(mem.total / (1024**2), 1),
            }
        except Exception:
            return {"gpu_percent": 0.0, "vram_percent": 0.0, "gpu_name": "GPU Telemetry Unavailable", "vram_used_mb": 0.0, "vram_total_mb": 0.0}

    def snapshot(self) -> dict[str, Any]:
        cpu_pct = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        disk_root = "C:\\" if platform.system() == "Windows" else "/"
        disk = psutil.disk_usage(disk_root)

        now = time.time()
        net = psutil.net_io_counters()
        dt = max(0.1, now - self._last_net_ts)
        sent_mbps = round(((net.bytes_sent - self._last_net.bytes_sent) * 8) / (dt * 1_000_000), 3)
        recv_mbps = round(((net.bytes_recv - self._last_net.bytes_recv) * 8) / (dt * 1_000_000), 3)
        self._last_net = net
        self._last_net_ts = now

        battery_info: dict[str, Any] | None = None
        try:
            bat = psutil.sensors_battery()
            if bat is not None:
                battery_info = {"percent": round(bat.percent, 1), "plugged_in": bool(bat.power_plugged)}
        except Exception:
            battery_info = None

        processes: list[dict[str, Any]] = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                info = proc.info
                processes.append(
                    {
                        "pid": info["pid"],
                        "name": info.get("name") or "unknown",
                        "cpu_percent": round(float(info.get("cpu_percent") or 0.0), 1),
                        "memory_percent": round(float(info.get("memory_percent") or 0.0), 2),
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        processes.sort(key=lambda p: (p["memory_percent"], p["cpu_percent"]), reverse=True)

        gpu = self._read_gpu()
        return {
            "source": "local_agent",
            "hostname": platform.node(),
            "os": f"{platform.system()} {platform.release()}",
            "cpu_percent": round(cpu_pct, 2),
            "cpu_cores": psutil.cpu_count(logical=True) or 1,
            **gpu,
            "ram_percent": round(vm.percent, 2),
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "disk_percent": round(disk.percent, 2),
            "disk_used_gb": round(disk.used / (1024**3), 2),
            "disk_total_gb": round(disk.total / (1024**3), 2),
            "network_sent_mbps": max(0.0, sent_mbps),
            "network_recv_mbps": max(0.0, recv_mbps),
            "battery": battery_info,
            "top_processes": processes[:8],
            "timestamp": time.time(),
        }


system_monitor = SystemMonitor()
