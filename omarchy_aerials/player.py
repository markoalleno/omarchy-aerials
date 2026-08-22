from __future__ import annotations

import json
import os
import signal
import subprocess
from pathlib import Path


def monitors() -> list[str]:
    try:
        data = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"], text=True))
        return [item["name"] for item in data]
    except (FileNotFoundError, subprocess.SubprocessError, json.JSONDecodeError):
        return ["*"]


def stop(state: Path) -> None:
    pidfile = state / "players.json"
    if not pidfile.exists():
        return
    saved = json.loads(pidfile.read_text())
    records = saved if isinstance(saved, list) else saved.get("players", [])
    for record in records:
        pid = record if isinstance(record, int) else record["pid"]
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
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
        records.append({"pid": process.pid, "monitor": screen, "video": str(video), "paused": False})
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
        record["paused"] = paused
    pidfile.write_text(json.dumps(saved))


def signal_players(state: Path, action: int) -> None:
    pidfile = state / "players.json"
    if pidfile.exists():
        saved = json.loads(pidfile.read_text())
        records = saved if isinstance(saved, list) else saved.get("players", [])
        for record in records:
            pid = record if isinstance(record, int) else record["pid"]
            try:
                os.kill(pid, action)
            except ProcessLookupError:
                pass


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
            try:
                os.kill(record["pid"], signal.SIGSTOP if should_pause else signal.SIGCONT)
                record["paused"] = should_pause
                changed = True
            except ProcessLookupError:
                pass
    if changed:
        pidfile.write_text(json.dumps(saved))
