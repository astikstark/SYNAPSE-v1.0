from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import webbrowser
from pathlib import Path
from typing import Any

import psutil


class ApplicationManager:
    """Inspects running processes and safely launches installed Windows apps, UWP Store apps, or URLs."""

    # Curated desktop aliases -> CLI / protocol / display name hints
    APP_ALIASES: dict[str, dict[str, Any]] = {
        "whatsapp": {"names": ["whatsapp"], "protocol": "whatsapp:", "web": "https://web.whatsapp.com"},
        "vscode": {"names": ["visual studio code"], "cli": ["code"], "web": None},
        "vs code": {"names": ["visual studio code"], "cli": ["code"], "web": None},
        "development workspace": {"names": ["visual studio code"], "cli": ["code"], "web": None},
        "workspace": {"names": ["visual studio code"], "cli": ["code"], "web": None},
        "code": {"names": ["visual studio code"], "cli": ["code"], "web": None},
        "notepad": {"names": ["notepad"], "cli": ["notepad.exe"]},
        "calculator": {"names": ["calculator"], "cli": ["calc.exe"]},
        "calc": {"names": ["calculator"], "cli": ["calc.exe"]},
        "explorer": {"names": ["file explorer"], "cli": ["explorer.exe"]},
        "terminal": {"names": ["terminal", "windows terminal"], "cli": ["wt.exe"]},
        "chrome": {"names": ["google chrome"], "cli": ["chrome.exe", "chrome"]},
        "edge": {"names": ["microsoft edge"], "cli": ["msedge.exe", "msedge"]},
        "spotify": {"names": ["spotify"], "protocol": "spotify:"},
        "telegram": {"names": ["telegram desktop", "telegram"], "protocol": "tg:"},
        "discord": {"names": ["discord"], "protocol": ["discord.exe"]},
        "slack": {"names": ["slack"], "protocol": "slack:"},
        "paint": {"names": ["paint"], "cli": ["mspaint.exe"]},
        "settings": {"names": ["settings"], "protocol": "ms-settings:"},
    }

    BLOCKED_EXECUTABLES = {
        "cmd",
        "cmd.exe",
        "powershell",
        "powershell.exe",
        "pwsh",
        "pwsh.exe",
        "regedit",
        "regedit.exe",
        "reg.exe",
        "diskpart",
        "diskpart.exe",
        "format.com",
        "taskkill.exe",
        "net.exe",
        "sc.exe",
    }

    WEB_SHORTCUTS: dict[str, str] = {
        "youtube": "https://www.youtube.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "notion": "https://www.notion.so",
        "google": "https://www.google.com",
        "chatgpt": "https://chatgpt.com",
    }

    def __init__(self) -> None:
        self._start_apps_cache: list[dict[str, str]] = []
        self._cache_ts: float = 0.0

    def list_running_apps(self, limit: int = 30) -> list[dict[str, Any]]:
        apps: list[dict[str, Any]] = []
        for proc in psutil.process_iter(["pid", "name", "status"]):
            try:
                info = proc.info
                apps.append({"pid": info["pid"], "name": info.get("name"), "status": info.get("status")})
                if len(apps) >= limit:
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return apps

    @staticmethod
    def extract_app_query(raw_target: str) -> str:
        text = raw_target.strip()
        # Remove orchestrator prefix like "[system_agent] " if present
        text = re.sub(r"^\[[^\]]+\]\s*", "", text)
        # Strip leading action verbs and polite filler words
        text = re.sub(
            r"^(?:please\s+)?(?:can\s+you\s+)?(?:open|launch|start|run|execute|boot)\s+(?:the\s+)?",
            "",
            text,
            flags=re.I,
        )
        text = re.sub(r"\s+(?:app|application|program|desktop|for\s+me|please)$", "", text, flags=re.I)
        return text.strip().strip("\"'")

    def _get_windows_start_apps(self, force_refresh: bool = False) -> list[dict[str, str]]:
        now = time.time()
        if self._start_apps_cache and not force_refresh and (now - self._cache_ts) < 300:
            return self._start_apps_cache
        if os.name != "nt":
            return []
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout.strip())
                items = data if isinstance(data, list) else [data]
                parsed = [
                    {"Name": str(item.get("Name", "")), "AppID": str(item.get("AppID", ""))}
                    for item in items
                    if isinstance(item, dict) and item.get("Name") and item.get("AppID")
                ]
                self._start_apps_cache = parsed
                self._cache_ts = now
                return parsed
        except Exception:
            pass
        return self._start_apps_cache

    def _find_start_app(self, query: str) -> dict[str, str] | None:
        apps = self._get_windows_start_apps()
        q = query.lower().strip()
        if not q:
            return None
        # Exact name match first
        for app in apps:
            if app["Name"].lower() == q:
                return app
        # Prefix / alias / substring match
        alias_names = self.APP_ALIASES.get(q, {}).get("names", [q])
        for candidate in alias_names:
            for app in apps:
                if app["Name"].lower() == candidate:
                    return app
        for candidate in alias_names:
            for app in apps:
                if candidate in app["Name"].lower():
                    return app
        return None

    def _is_blocked_name(self, value: str) -> bool:
        base = Path(value.strip()).name.lower()
        return base in self.BLOCKED_EXECUTABLES or any(b in value.lower() for b in ["powershell", "cmd.exe", "regedit", "diskpart"])

    def launch(self, target: str, workspace_path: str | None = None) -> dict[str, Any]:
        clean = self.extract_app_query(target)
        key = clean.lower()

        if not clean:
            return {"ok": False, "error": "No application or URL target specified."}

        if self._is_blocked_name(clean):
            return {"ok": False, "error": f"Executable '{clean}' is blocked from direct app launch; use risk-gated command runner."}

        # 1. Explicit http/https URL or known web shortcut
        if re.match(r"^https?://", key) or re.match(r"^[a-z0-9-]+\.[a-z]{2,}(/.*)?$", key):
            url = clean if re.match(r"^https?://", key) else f"https://{clean}"
            opened = webbrowser.open(url)
            return {"ok": bool(opened), "app": clean, "launch_method": "browser_url", "url": url}

        if key in self.WEB_SHORTCUTS:
            url = self.WEB_SHORTCUTS[key]
            opened = webbrowser.open(url)
            return {"ok": bool(opened), "app": clean, "launch_method": "browser_shortcut", "url": url}

        # 2. Windows Start Menu / UWP Store AppID lookup (handles WhatsApp, Spotify, Telegram, Chrome, Edge, VS Code, etc.)
        start_app = self._find_start_apps_and_launch(key, workspace_path)
        if start_app is not None:
            return start_app

        # 3. Direct safe CLI executable on PATH (with optional workspace path)
        alias = self.APP_ALIASES.get(key)
        cli_candidates = list(alias.get("cli", [])) if alias else []
        for candidate in cli_candidates:
            exe = shutil.which(candidate)
            if exe:
                args = [exe]
                if workspace_path and Path(workspace_path).exists():
                    args.append(str(Path(workspace_path)))
                proc = subprocess.Popen(args, shell=False)
                return {
                    "ok": True,
                    "app": clean,
                    "pid": proc.pid,
                    "launch_method": "executable",
                    "command": args,
                }

        # 4. Windows URI protocol fallback (e.g., whatsapp:, spotify:, ms-settings:)
        if alias and isinstance(alias.get("protocol"), str) and os.name == "nt":
            proto = alias["protocol"]
            try:
                os.startfile(proto)  # type: ignore[attr-defined]
                return {"ok": True, "app": clean, "launch_method": "protocol_uri", "protocol": proto}
            except Exception:
                if alias.get("web"):
                    webbrowser.open(str(alias["web"]))
                    return {"ok": True, "app": clean, "launch_method": "web_fallback", "url": alias["web"]}

        return {
            "ok": False,
            "error": f"Application '{clean}' was not found among installed Windows apps or safe launch targets.",
        }

    def _find_start_apps_and_launch(self, key: str, workspace_path: str | None) -> dict[str, Any] | None:
        start_app = self._find_start_app(key)
        if not start_app:
            return None

        app_name = start_app["Name"]
        app_id = start_app["AppID"]
        if self._is_blocked_name(app_name) or self._is_blocked_name(app_id):
            return {"ok": False, "error": f"Blocked system executable '{app_name}'"}

        # If workspace_path is given for VS Code / Terminal / Explorer, prefer direct CLI with workspace path
        alias = self.APP_ALIASES.get(key)
        if workspace_path and Path(workspace_path).exists() and alias and alias.get("cli"):
            for cli in alias["cli"]:
                exe = shutil.which(cli)
                if exe:
                    proc = subprocess.Popen([exe, str(Path(workspace_path))], shell=False)
                    return {
                        "ok": True,
                        "app": app_name,
                        "pid": proc.pid,
                        "launch_method": "executable_workspace",
                        "command": [exe, str(Path(workspace_path))],
                    }

        # Launch via Windows Shell AppsFolder (works for Store/UWP apps like WhatsApp, Spotify, Telegram, Calculator, AND Win32 StartApps!)
        try:
            proc = subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"], shell=False)
            return {
                "ok": True,
                "app": app_name,
                "app_id": app_id,
                "pid": proc.pid,
                "launch_method": "windows_apps_folder",
            }
        except Exception as exc:
            # Fallback to protocol if configured
            if alias and isinstance(alias.get("protocol"), str) and os.name == "nt":
                try:
                    os.startfile(alias["protocol"])  # type: ignore[attr-defined]
                    return {"ok": True, "app": app_name, "launch_method": "protocol_uri", "protocol": alias["protocol"]}
                except Exception:
                    pass
            return {"ok": False, "error": f"Failed to launch '{app_name}': {exc}"}


application_manager = ApplicationManager()
