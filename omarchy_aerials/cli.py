from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from . import catalog, config, player


def videos() -> list[Path]:
    return list((config.paths()["cache"] / "videos").glob("*.mov"))


def download(item: dict, destination: Path) -> None:
    suffix = Path(urlparse(item["url"]).path).suffix or ".mov"
    target = destination / f'{item["id"]}{suffix}'
    if target.exists():
        return
    partial = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(item["url"], headers={"User-Agent": "omarchy-aerials/0.1"})
    with urllib.request.urlopen(request, timeout=120) as source, partial.open("wb") as output:
        shutil.copyfileobj(source, output, length=1024 * 1024)
    partial.replace(target)


def cmd_sync(args: argparse.Namespace) -> None:
    cfg, p = config.load(), config.paths()
    assets = catalog.refresh(p["cache"], cfg["source"]) if args.refresh or not catalog.load(p["cache"]) else catalog.load(p["cache"])
    items = catalog.downloadable(assets, cfg["quality"])
    directory = p["cache"] / "videos"
    directory.mkdir(parents=True, exist_ok=True)
    limit = args.count if args.count is not None else int(cfg["cache_count"])
    existing = {file.stem for file in directory.glob("*.mov")}
    pending = [item for item in items if item["id"] not in existing]
    count = len(pending) if limit == 0 else max(0, limit - len(existing))
    for index, item in enumerate(pending[:count], 1):
        print(f'[{index}/{count}] {item["name"]}', flush=True)
        download(item, directory)
        cap = float(cfg["max_cache_gb"])
        if cap and sum(f.stat().st_size for f in directory.glob("*.mov")) >= cap * 1024**3:
            print("Storage cap reached.")
            break
    print(f"Cached {len(videos())} aerials in {directory}")


def cmd_next(_args: argparse.Namespace) -> None:
    cfg, p = config.load(), config.paths()
    choices = videos()
    location = getattr(_args, "location", None) or cfg.get("location", "")
    favorites_only = getattr(_args, "favorites", False)
    if location or favorites_only:
        assets = {str(item.get("id") or item.get("shotID")): item for item in catalog.load(p["cache"])}
        favorites_file = p["state"] / "favorites.json"
        favorites = set(json.loads(favorites_file.read_text())) if favorites_file.exists() else set()
        choices = [file for file in choices if (not favorites_only or file.stem in favorites) and (not location or location.lower() in str(assets.get(file.stem, {})).lower())]
    random.shuffle(choices)
    player.play(choices, p["state"], cfg["hardware_decode"], cfg["per_monitor"])


def cmd_favorite(_args: argparse.Namespace) -> None:
    p = config.paths()
    current_file = p["state"] / "players.json"
    if not current_file.exists():
        raise RuntimeError("No aerial is currently playing.")
    current = json.loads(current_file.read_text()).get("players", [])
    ids = {Path(item["video"]).stem for item in current}
    favorites_file = p["state"] / "favorites.json"
    favorites = set(json.loads(favorites_file.read_text())) if favorites_file.exists() else set()
    if ids <= favorites:
        favorites -= ids
        action = "Removed from"
    else:
        favorites |= ids
        action = "Added to"
    favorites_file.write_text(json.dumps(sorted(favorites)))
    print(f"{action} favorites: {', '.join(sorted(ids))}")


def cmd_menu(_args: argparse.Namespace) -> None:
    if not shutil.which("rofi"):
        raise RuntimeError("rofi is required for the menu")
    options = ["Next", "Pause", "Resume", "Toggle favorite", "Play favorites"]
    result = subprocess.run(["rofi", "-dmenu", "-p", "Aerials"], input="\n".join(options), text=True, capture_output=True)
    choice = result.stdout.strip()
    actions = {
        "Next": lambda: cmd_next(_args),
        "Pause": lambda: player.signal_players(config.paths()["state"], signal.SIGSTOP),
        "Resume": lambda: player.signal_players(config.paths()["state"], signal.SIGCONT),
        "Toggle favorite": lambda: cmd_favorite(_args),
        "Play favorites": lambda: cmd_next(argparse.Namespace(favorites=True, location=None)),
    }
    if choice in actions:
        actions[choice]()


def cmd_daemon(_args: argparse.Namespace) -> None:
    cfg = config.load()
    next_change = 0.0
    while True:
        now = time.monotonic()
        if now >= next_change:
            cmd_next(_args)
            next_change = now + max(1, int(cfg["cycle_minutes"])) * 60
        if cfg["auto_pause"]:
            player.update_covered(config.paths()["state"], float(cfg["covered_threshold"]))
        time.sleep(2)


def cmd_install(_args: argparse.Namespace) -> None:
    file = config.ensure()
    user_dir = Path.home() / ".config/systemd/user"
    user_dir.mkdir(parents=True, exist_ok=True)
    executable = shutil.which("omarchy-aerials") or str(Path(sys.argv[0]).resolve())
    service = user_dir / "omarchy-aerials.service"
    service.write_text("\n".join([
        "[Unit]", "Description=Omarchy Aerials live wallpaper", "After=graphical-session.target",
        "[Service]", f"ExecStart={executable} daemon", "Restart=on-failure", "RestartSec=3",
        "[Install]", "WantedBy=default.target", "",
    ]))
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", service.name], check=False)
    print(f"Installed. Configure {file}; then run `omarchy-aerials sync`.")


def cmd_status(_args: argparse.Namespace) -> None:
    p, cfg = config.paths(), config.load()
    files = videos()
    size = sum(file.stat().st_size for file in files)
    running = (p["state"] / "players.json").exists()
    print(json.dumps({"running": running, "cached": len(files), "cache_gb": round(size / 1024**3, 2), "quality": cfg["quality"], "cache_target": cfg["cache_count"]}, indent=2))


def cmd_waybar(_args: argparse.Namespace) -> None:
    p = config.paths()
    count = len(videos())
    state = p["state"] / "players.json"
    paused = False
    if state.exists():
        paused = any(item.get("paused") for item in json.loads(state.read_text()).get("players", []))
    print(json.dumps({"text": "󰔎", "tooltip": f"Omarchy Aerials: {count} cached" + (" (auto-paused)" if paused else ""), "class": "paused" if paused else "playing"}))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="omarchy-aerials", description="Apple TV-style aerial wallpapers for Omarchy")
    commands = root.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync", help="refresh the Apple catalog and fill the cache")
    sync.add_argument("--count", type=int, help="target count; 0 downloads every catalog item")
    sync.add_argument("--refresh", action="store_true", help="force catalog refresh")
    sync.set_defaults(func=cmd_sync)
    for name, function in (("daemon", cmd_daemon), ("install", cmd_install), ("status", cmd_status), ("favorite", cmd_favorite), ("menu", cmd_menu)):
        command = commands.add_parser(name)
        command.set_defaults(func=function)
    for name in ("next", "start"):
        command = commands.add_parser(name)
        command.add_argument("--location", help="match catalog metadata (for example, Hawaii or space)")
        command.add_argument("--favorites", action="store_true", help="choose only saved favorites")
        command.set_defaults(func=cmd_next)
    waybar = commands.add_parser("waybar"); waybar.set_defaults(func=cmd_waybar)
    pause = commands.add_parser("pause"); pause.set_defaults(func=lambda _a: player.signal_players(config.paths()["state"], signal.SIGSTOP))
    resume = commands.add_parser("resume"); resume.set_defaults(func=lambda _a: player.signal_players(config.paths()["state"], signal.SIGCONT))
    stop = commands.add_parser("stop"); stop.set_defaults(func=lambda _a: player.stop(config.paths()["state"]))
    configure = commands.add_parser("config"); configure.set_defaults(func=lambda _a: print(config.ensure()))
    return root


def main() -> None:
    args = parser().parse_args()
    try:
        args.func(args)
    except (RuntimeError, OSError) as error:
        print(f"omarchy-aerials: {error}", file=sys.stderr)
        raise SystemExit(1)
