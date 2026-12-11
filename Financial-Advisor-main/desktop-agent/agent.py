"""
Optional Opt-In Windows Desktop Companion Daemon for JARVIS Financial OS.

Capabilities:
  - Authenticated one-time pairing (`--pair`) saving device credentials cleanly
  - Outbound HTTPS/HTTP polling (`heartbeat` + `/commands/next` + `/commands/{job_id}/result`)
  - Local enforcement of strict allowlist (`calculator`, `notepad`, `financial_os_browser`) with shell=False
  - Optional Windows System Tray icon (`pystray` + `Pillow`) and opt-in local double-clap audio wake (`sounddevice`)
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from typing import Any, Optional
import webbrowser

import httpx
import psutil

from clap_dsp import DesktopDoubleClapDetector
from security import resolve_safe_user_path, validate_app_launch


CONFIG_DIR = Path.home() / ".financial_os_jarvis"
CONFIG_FILE = CONFIG_DIR / "device.json"


def _save_credentials(data: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    secret = data.get("device_token")
    stored = dict(data)
    try:
        import keyring
        if secret and data.get("device_id"):
            keyring.set_password("financial_os_jarvis", str(data["device_id"]), str(secret))
            stored["token_in_keyring"] = True
            stored.pop("device_token", None)
    except Exception:
        pass
    CONFIG_FILE.write_text(json.dumps(stored, indent=2), encoding="utf-8")
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except Exception:
        pass


def _load_credentials() -> Optional[dict[str, Any]]:
    if not CONFIG_FILE.exists():
        return None
    data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    if data.get("token_in_keyring") and not data.get("device_token"):
        try:
            import keyring
            data["device_token"] = keyring.get_password("financial_os_jarvis", str(data["device_id"]))
        except Exception:
            pass
    return data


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
        if not (app_url.startswith("http://localhost:") or app_url.startswith("http://127.0.0.1:") or app_url.startswith("https://")):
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


def pair_device(server_url: str, pairing_code: str, user_access_token: str, device_name: Optional[str] = None) -> dict[str, Any]:
    base = server_url.rstrip("/")
    res = httpx.post(
        f"{base}/api/v1/jarvis/devices/pair/complete",
        headers={"Authorization": f"Bearer {user_access_token}"},
        json={
            "pairing_code": pairing_code.strip().upper(),
            "device_name": device_name or socket.gethostname(),
            "platform": "windows" if os.name == "nt" else "linux",
            "allowed_capabilities": ["desktop.open_app", "desktop.system_stats"],
        },
        timeout=10.0,
    )
    res.raise_for_status()
    payload = res.json()
    saved = {
        "server_url": base,
        "frontend_url": os.getenv("FINANCIAL_OS_URL", "http://localhost:3000"),
        "device_id": payload["device_id"],
        "device_name": payload["device_name"],
        "device_token": payload["device_token"],
        "allowed_capabilities": payload.get("allowed_capabilities", []),
    }
    _save_credentials(saved)
    return saved


def run_single_poll_cycle(cfg: dict[str, Any], client: Optional[httpx.Client] = None, executor=execute_allowlisted_app) -> dict[str, Any]:
    """Execute one authenticated heartbeat + claim + receipt cycle safely."""
    base = cfg["server_url"].rstrip("/")
    did = cfg["device_id"]
    headers = {"X-Device-Token": cfg["device_token"]}
    owns_client = client is None
    cli = client or httpx.Client(timeout=10.0)
    try:
        hb = cli.post(f"{base}/api/v1/jarvis/devices/{did}/heartbeat", headers=headers)
        hb.raise_for_status()
        nxt = cli.get(f"{base}/api/v1/jarvis/devices/{did}/commands/next", headers=headers)
        nxt.raise_for_status()
        job = nxt.json().get("job")
        if not job:
            return {"alive": True, "executed_job": None}

        job_id = job["job_id"]
        cap = job.get("capability")
        args = job.get("arguments") or {}
        if cap != "desktop.open_app":
            cli.post(
                f"{base}/api/v1/jarvis/devices/{did}/commands/{job_id}/result",
                headers=headers,
                json={"status": "FAILED", "error": f"Disallowed local capability '{cap}'"},
            )
            return {"alive": True, "executed_job": job_id, "status": "FAILED"}

        try:
            out = executor(str(args.get("app_id", "")), app_url=cfg.get("frontend_url", "http://localhost:3000"))
            st = "SUCCEEDED" if out.get("status") == "SUCCEEDED" else "FAILED"
            cli.post(
                f"{base}/api/v1/jarvis/devices/{did}/commands/{job_id}/result",
                headers=headers,
                json={"status": st, "output": out},
            )
            return {"alive": True, "executed_job": job_id, "status": st, "output": out}
        except Exception as exc:
            cli.post(
                f"{base}/api/v1/jarvis/devices/{did}/commands/{job_id}/result",
                headers=headers,
                json={"status": "FAILED", "error": str(exc)},
            )
            return {"alive": True, "executed_job": job_id, "status": "FAILED", "error": str(exc)}
    finally:
        if owns_client:
            cli.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="JARVIS Financial OS Windows Companion")
    parser.add_argument("--pair", action="store_true", help="Pair this machine with your Financial OS account")
    parser.add_argument("--server", default="http://127.0.0.1:8000", help="Backend API base URL")
    parser.add_argument("--code", help="Pairing code from /api/v1/jarvis/devices/pair/start")
    parser.add_argument("--token", help="Authenticated user access token for one-time pairing")
    parser.add_argument("--clap-wake", action="store_true", help="Enable opt-in local double-clap audio listener (requires sounddevice)")
    parser.add_argument("--interval", type=float, default=3.0, help="Poll/heartbeat interval in seconds")
    args = parser.parse_args()

    if args.pair:
        if not args.code or not args.token:
            print("Provide --code and --token to complete device pairing.")
            return 1
        saved = pair_device(args.server, args.code, args.token)
        print(f"Paired device '{saved['device_name']}' (id={saved['device_id']}).")
        return 0

    cfg = _load_credentials()
    if not cfg or not cfg.get("device_token"):
        print("Desktop companion is not paired yet. Run with --pair --code <CODE> --token <JWT> first.")
        return 1

    clap_stream = None
    detector = DesktopDoubleClapDetector()
    if args.clap_wake:
        try:
            import sounddevice as sd
            sample_rate = 16000
            start_ts = time.monotonic()

            def _audio_cb(indata, frames, time_info, status):
                samples = [float(x[0]) for x in indata]
                ts_ms = (time.monotonic() - start_ts) * 1000.0
                if detector.process_frame(samples, ts_ms):
                    execute_allowlisted_app("financial_os_browser", app_url=cfg.get("frontend_url", "http://localhost:3000"))

            clap_stream = sd.InputStream(samplerate=sample_rate, channels=1, blocksize=512, callback=_audio_cb)
            clap_stream.start()
            print("Local opt-in double-clap audio listener active.")
        except Exception as exc:
            print(f"Local clap-wake unavailable ({exc}); running command daemon only.")

    print(f"JARVIS desktop companion running for device '{cfg.get('device_name')}' -> {cfg['server_url']}")
    try:
        with httpx.Client(timeout=10.0) as client:
            while True:
                try:
                    run_single_poll_cycle(cfg, client=client)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code in (401, 403):
                        print("Device token revoked or invalid; stopping daemon.")
                        break
                except Exception as exc:
                    print(f"Poll warning: {exc}")
                time.sleep(max(1.0, args.interval))
    except KeyboardInterrupt:
        print("Desktop companion stopped cleanly.")
    finally:
        if clap_stream is not None:
            clap_stream.stop()
            clap_stream.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
