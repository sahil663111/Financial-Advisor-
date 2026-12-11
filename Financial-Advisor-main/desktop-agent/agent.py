"""
Optional opt-in Windows Desktop Companion for JARVIS Financial OS.
Runs strictly locally on 127.0.0.1 when launched by the user; default disabled.
Exposes allowlisted desktop launch (`calculator`, `notepad`, `financial_os_browser`),
system utilization metrics, and root-scoped filename lookup.
"""
import os
import subprocess
import webbrowser
from pathlib import Path
from typing import Any

import psutil

from security import validate_app_launch, resolve_safe_user_path


def get_system_stats() -> dict[str, Any]:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "memory_percent": mem.percent,
        "disk_percent": disk.percent,
    }


def execute_allowlisted_app(app_id: str, app_url: str = "http://localhost:3000") -> dict[str, Any]:
    cmd = validate_app_launch(app_id)
    if app_id == "financial_os_browser":
        if not (app_url.startswith("http://localhost:") or app_url.startswith("https://")):
            raise ValueError("Invalid Financial OS URL")
        webbrowser.open(app_url)
        return {"status": "SUCCEEDED", "app_id": app_id, "opened_url": app_url}

    if os.name == "nt":
        proc = subprocess.Popen(cmd, shell=False)
        return {"status": "SUCCEEDED", "app_id": app_id, "pid": proc.pid}
    return {"status": "UNSUPPORTED_OS", "app_id": app_id}


def search_authorized_files(query: str, roots: list[str], limit: int = 20) -> list[str]:
    allowed_roots = [Path(r) for r in roots if r]
    matches: list[str] = []
    needle = (query or "").strip().lower()
    if not needle:
        return matches

    for root in allowed_roots:
        safe_root = resolve_safe_user_path(str(root), allowed_roots)
        if not safe_root.exists():
            continue
        for item in safe_root.glob(f"*{needle}*"):
            safe_item = resolve_safe_user_path(str(item), allowed_roots)
            matches.append(str(safe_item))
            if len(matches) >= limit:
                return matches
    return matches
