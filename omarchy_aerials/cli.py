from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from . import catalog, config, control, player


def download(item: dict, destination: Path) -> None:
    suffix = Path(urlparse(item["url"]).path).suffix or ".mov"
    target = destination / f'{item["id"]}{suffix}'
    if target.exists():
        return
    partial = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(item["url"], headers={"User-Agent": "omarchy-aerials/0.1"})
    with catalog.open_url(request, timeout=120) as source, partial.open("wb") as output:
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
    print(f"Cached {len(control.videos())} aerials in {directory}")


def cmd_next(args: argparse.Namespace) -> None:
    control.next_aerial(location=getattr(args, "location", None) or "", favorites_only=getattr(args, "favorites", False))


def cmd_start(_args: argparse.Namespace) -> None:
    control.start()


def cmd_previous(_args: argparse.Namespace) -> None:
    control.previous_aerial()


def cmd_select(args: argparse.Namespace) -> None:
    control.select_aerial(getattr(args, "id", None), favorites_only=getattr(args, "favorites", False))


def cmd_favorite(_args: argparse.Namespace) -> None:
    control.save_favorite()


def cmd_frequency(args: argparse.Namespace) -> None:
    control.set_frequency(getattr(args, "minutes", None))


def cmd_menu(_args: argparse.Namespace) -> None:
    control.run_menu()


def cmd_tray(_args: argparse.Namespace) -> None:
    command, env = control.tray_command()
    os.execvpe(command[0], command, env)


def cmd_daemon(_args: argparse.Namespace) -> None:
    control.ensure_tray()
    next_change = 0.0
    while True:
        cfg = config.load()
        now = time.monotonic()
        if now >= next_change:
            control.next_aerial()
            next_change = now + max(1, int(cfg["cycle_minutes"])) * 60
        if cfg["auto_pause"]:
            player.update_covered(config.paths()["state"], float(cfg["covered_threshold"]))
        time.sleep(2)


def cmd_install(_args: argparse.Namespace) -> None:
    file = config.ensure()
    control.install_keybind()
    control.install_menu_entry()
    user_dir = Path.home() / ".config/systemd/user"
    user_dir.mkdir(parents=True, exist_ok=True)
    executable = shutil.which("omarchy-aerials") or str(Path(sys.argv[0]).resolve())
    service = user_dir / "omarchy-aerials.service"
    service.write_text("\n".join([
        "[Unit]",
        "Description=Omarchy Aerials live wallpaper",
        "After=graphical-session.target",
        "[Service]",
        f"ExecStart={executable} daemon",
        "Restart=on-failure",
        "RestartSec=3",
        "[Install]",
        "WantedBy=default.target",
        "",
    ]))
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", service.name], check=False)
    print(f"Installed. Menu: {control.KEYBIND}. Configure {file}; then run `omarchy-aerials sync`.")


def cmd_status(_args: argparse.Namespace) -> None:
    p, cfg = config.paths(), config.load()
    files = control.videos()
    size = sum(file.stat().st_size for file in files)
    running = (p["state"] / "players.json").exists()
    print(json.dumps({
        "running": running,
        "cached": len(files),
        "cache_gb": round(size / 1024**3, 2),
        "quality": cfg["quality"],
        "cache_target": cfg["cache_count"],
        "cycle_minutes": cfg["cycle_minutes"],
        "favorites": len(control.favorites()),
    }, indent=2))


def cmd_waybar(_args: argparse.Namespace) -> None:
    p = config.paths()
    count = len(control.videos())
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

    next_cmd = commands.add_parser("next", help="play a new random aerial")
    next_cmd.add_argument("--location", help="match catalog metadata (for example, Hawaii or space)")
    next_cmd.add_argument("--favorites", action="store_true", help="choose only saved favorites")
    next_cmd.set_defaults(func=cmd_next)

    start = commands.add_parser("start", help="resume or start playback")
    start.set_defaults(func=cmd_start)

    previous = commands.add_parser("previous", help="play the previous aerial")
    previous.set_defaults(func=cmd_previous)

    select = commands.add_parser("select", help="pick a cached aerial")
    select.add_argument("--id", help="play this catalog id without a menu")
    select.add_argument("--favorites", action="store_true")
    select.set_defaults(func=cmd_select)

    frequency = commands.add_parser("frequency", help="change how often aerials cycle")
    frequency.add_argument("minutes", nargs="?", type=int, choices=list(control.FREQUENCIES))
    frequency.set_defaults(func=cmd_frequency)

    for name, function in (
        ("daemon", cmd_daemon),
        ("install", cmd_install),
        ("status", cmd_status),
        ("favorite", cmd_favorite),
        ("menu", cmd_menu),
        ("tray", cmd_tray),
    ):
        command = commands.add_parser(name)
        command.set_defaults(func=function)

    waybar = commands.add_parser("waybar")
    waybar.set_defaults(func=cmd_waybar)
    commands.add_parser("pause").set_defaults(func=lambda _a: control.pause())
    commands.add_parser("resume").set_defaults(func=lambda _a: control.start())
    commands.add_parser("stop").set_defaults(func=lambda _a: player.stop(config.paths()["state"]))
    commands.add_parser("config").set_defaults(func=lambda _a: print(config.ensure()))
    return root


def main() -> None:
    args = parser().parse_args()
    try:
        args.func(args)
    except (RuntimeError, OSError) as error:
        print(f"omarchy-aerials: {error}", file=sys.stderr)
        raise SystemExit(1)
