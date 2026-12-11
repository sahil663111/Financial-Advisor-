# JARVIS V2 — Windows Desktop Companion Setup Guide

The `desktop-agent/` companion is **optional** and **disabled by default**. Financial OS works in web-only mode without installing it.

## 1. Installation (Windows)
```powershell
cd Financial-Advisor-main/desktop-agent
pip install -r requirements.txt
# Optional for local offline-browser clap listening via Windows microphone:
pip install sounddevice
```

## 2. Authenticated One-Time Pairing
1. Sign in to Financial OS in your browser and obtain a short-lived pairing code:
   `POST /api/v1/jarvis/devices/pair/start` (5-minute expiry, one-time use).
2. Run pairing on your Windows machine:
```powershell
python agent.py --pair --server http://127.0.0.1:8000 --code YOUR_CODE --token YOUR_JWT_TOKEN
```
Credentials are stored via Windows Credential Manager (`keyring` when installed) with `~/.financial_os_jarvis/device.json` fallback (`0600`). No raw device secrets are logged.

## 3. Running the Companion Daemon
```powershell
# Command-polling daemon only (heartbeat + allowlisted app launch receipts):
python agent.py --server http://127.0.0.1:8000

# With optional opt-in local double-clap audio listener (wakes browser even when closed):
python agent.py --server http://127.0.0.1:8000 --clap-wake
```

## 4. Security Boundaries & Revocation
- **Allowlisted binaries only**: `calculator` (`calc.exe`), `notepad` (`notepad.exe`), and `financial_os_browser` via `subprocess.Popen(..., shell=False)`. Arbitrary shells (`powershell`, `cmd`, `python`), unapproved executables, and `..` / symlink path traversals raise `PermissionError`.
- **Heartbeat & expiry verification**: Server queues jobs ONLY when `last_seen_at` is within 90 seconds; unclaimed jobs expire automatically (`60s` TTL).
- **Revoke anytime**: `DELETE /api/v1/jarvis/devices/{device_id}` immediately causes subsequent polls/heartbeats to fail closed with `403`.
- **Important testing status note**: Allowlist path/executable checks, pairing, heartbeat, job polling/claim/receipt, expiry, and revocation were verified in automated backend tests (`test_jarvis_controller.py`). Live background tray/audio execution via `sounddevice` on physical Windows desktop hardware awaits manual user acceptance testing.
