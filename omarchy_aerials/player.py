from __future__ import annotations

import json
import os
import signal
import subprocess
from pathlib import Path

PLAYER_COMMS = {"mpvpaper"}


def monitors() -> list[str]:
    try:
        data = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"], text=True))
        return [item["name"] for item in data]
    except (FileNotFoundError, subprocess.SubprocessError, json.JSONDecodeError):
        return ["*"]


def process_fingerprint(pid: int) -> dict | None:
    try:
        comm = Path(f"/proc/{pid}/comm").read_text().rstrip("\n")
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    close = stat.rfind(")")
    if close == -1:
        return None
    fields = stat[close + 2 :].split()
    if len(fields) < 20:
        return None
    return {"pid": int(pid), "comm": comm, "starttime": fields[19]}


def is_player_process(pid: int, fingerprint: dict | None = None) -> bool:
    if not isinstance(fingerprint, dict):
        return False
    starttime = str(fingerprint.get("starttime") or "")
    recorded_comm = fingerprint.get("comm")
    if not starttime or recorded_comm not in PLAYER_COMMS:
        return False
    current = process_fingerprint(pid)
    if current is None or current["comm"] not in PLAYER_COMMS:
        return False
    if int(fingerprint.get("pid", pid)) != int(pid):
        return False
    return current["starttime"] == starttime


def _player_pid(record) -> int | None:
    try:
        return int(record if isinstance(record, int) else record["pid"])
    except (TypeError, ValueError, KeyError):
        return None


def signal_player(record, action: int) -> bool:
    pid = _player_pid(record)
    fingerprint = record if isinstance(record, dict) else None
    if pid is None or not is_player_process(pid, fingerprint):
        return False
    try:
        os.kill(pid, action)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def stop(state: Path) -> None:
    pidfile = state / "players.json"
    if not pidfile.exists():
        return
    saved = json.loads(pidfile.read_text())
    records = saved if isinstance(saved, list) else saved.get("players", [])
    for record in records:
        if isinstance(record, dict) and record.get("paused"):
            signal_player(record, signal.SIGCONT)
        signal_player(record, signal.SIGTERM)
    pidfile.unlink(missing_ok=True)


def play(videos: list[Path], state: Path, hwdec: str, per_monitor: bool) -> list[dict]:
    if not videos:
        raise RuntimeError("No cached aerials. Run `omarchy-aerials sync` first.")
    stop(state)
    screens = monitors() if per_monitor else ["*"]
    records = []
    for index, screen in enumerate(screens):
        video = videos[index % len(videos)]
        args = ["mpvpaper", "-o", f"no-audio loop-file=inf hwdec={hwdec} panscan=1.0", screen, str(video)]
        process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        fingerprint = process_fingerprint(process.pid)
        if not fingerprint or not fingerprint.get("starttime"):
            process.kill()
            raise RuntimeError("mpvpaper started without a verifiable process fingerprint")
        records.append({
            "pid": process.pid,
            "monitor": screen,
            "video": str(video),
            "paused": False,
            "comm": fingerprint["comm"],
            "starttime": fingerprint["starttime"],
        })
    state.mkdir(parents=True, exist_ok=True)
    (state / "players.json").write_text(json.dumps({"players": records}))
    return records


def set_paused(state: Path, paused: bool) -> None:
    action = signal.SIGSTOP if paused else signal.SIGCONT
    signal_players(state, action)
    pidfile = state / "players.json"
    if not pidfile.exists():
        return
    saved = json.loads(pidfile.read_text())
    for record in saved.get("players", []):
        if signal_player(record, 0):
            record["paused"] = paused
    pidfile.write_text(json.dumps(saved))


def signal_players(state: Path, action: int) -> None:
    pidfile = state / "players.json"
    if not pidfile.exists():
        return
    saved = json.loads(pidfile.read_text())
    records = saved if isinstance(saved, list) else saved.get("players", [])
    for record in records:
        signal_player(record, action)


def update_covered(state: Path, threshold: float) -> None:
    """Pause each wallpaper whose monitor is mostly obscured by tiled windows."""
    pidfile = state / "players.json"
    if not pidfile.exists():
        return
    try:
        screens = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"], text=True))
        clients = json.loads(subprocess.check_output(["hyprctl", "-j", "clients"], text=True))
    except (FileNotFoundError, subprocess.SubprocessError, json.JSONDecodeError):
        return
    coverage: dict[str, float] = {}
    for screen in screens:
        width, height = screen["width"], screen["height"]
        workspace = screen.get("activeWorkspace", {}).get("id")
        covered = 0
        for client in clients:
            if client.get("workspace", {}).get("id") != workspace or client.get("floating") or client.get("hidden"):
                continue
            x, y = client.get("at", [0, 0])
            w, h = client.get("size", [0, 0])
            left, top = max(x, screen["x"]), max(y, screen["y"])
            right, bottom = min(x + w, screen["x"] + width), min(y + h, screen["y"] + height)
            covered += max(0, right - left) * max(0, bottom - top)
        coverage[screen["name"]] = min(1.0, covered / max(1, width * height))
    saved = json.loads(pidfile.read_text())
    changed = False
    for record in saved.get("players", []):
        should_pause = coverage.get(record["monitor"], 0) >= threshold
        if should_pause != record.get("paused", False):
            if signal_player(record, signal.SIGSTOP if should_pause else signal.SIGCONT):
                record["paused"] = should_pause
                changed = True
    if changed:
        pidfile.write_text(json.dumps(saved))
