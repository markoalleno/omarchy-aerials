from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import catalog, config, control, player


def cmd_sync(args: argparse.Namespace) -> None:
    cfg, p = config.load(), config.paths()
    assets = catalog.refresh(p["cache"], cfg["source"]) if args.refresh or not catalog.load(p["cache"]) else catalog.load(p["cache"])
    items = catalog.films(assets, cfg["quality"])
    directory = p["cache"] / "videos"
    directory.mkdir(parents=True, exist_ok=True)
    existing = {file.stem for file in directory.glob("*.mov")}
    names = [name for name in (getattr(args, "name", None) or []) if name]
    ids = [ident for ident in (getattr(args, "ids", None) or []) if ident]
    pending, extra_wanted, mode = catalog.plan_sync(
        items,
        existing,
        list(cfg.get("wanted") or []),
        count=args.count,
        names=names,
        ids=ids,
    )
    if extra_wanted:
        wanted = list(dict.fromkeys([*(cfg.get("wanted") or []), *extra_wanted]))
        config.save({"wanted": wanted})
        cfg = config.load()
    if mode == "none":
        print("No aerials selected. Open settings to pick films by name:")
        print("  omarchy-aerials settings")
        print("Or download by name, for example:")
        print('  omarchy-aerials sync --name "Korea and Japan Night" --name Hawaii')
        print("Random fill is opt-in: omarchy-aerials sync --count 100")
        return
    if not pending:
        print(f"Cached {len(control.videos())} aerials in {directory} (nothing new to download)")
        return
    cap = float(cfg["max_cache_gb"])
    for index, item in enumerate(pending, 1):
        print(f'[{index}/{len(pending)}] {item["label"]}', flush=True)
        try:
            limit = catalog.cache_download_limit(directory, cap)
            catalog.download(item, directory, max_bytes=limit)
        except catalog.CacheLimitReached as error:
            print(error)
            break
    print(f"Cached {len(control.videos())} aerials in {directory}")


def cmd_catalog(args: argparse.Namespace) -> None:
    cfg, p = config.load(), config.paths()
    assets = catalog.refresh(p["cache"], cfg["source"]) if args.refresh or not catalog.load(p["cache"]) else catalog.load(p["cache"])
    items = catalog.films(assets, cfg["quality"])
    cached = {file.stem for file in control.videos()}
    wanted = set(cfg.get("wanted") or [])
    query = (getattr(args, "query", None) or "").strip().lower()
    for item in items:
        if query and query not in item["label"].lower() and query not in item["name"].lower() and query not in item["id"].lower():
            continue
        mark = "cached" if item["id"] in cached else "missing"
        keep = "*" if item["id"] in wanted else " "
        print(f"{keep} {mark:7}  {item['category']:<11}  {item['label']}")


def cmd_settings(_args: argparse.Namespace) -> None:
    from . import settings

    settings.show()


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


def cmd_daemon(args: argparse.Namespace) -> None:
    if not getattr(args, "no_tray", False):
        control.ensure_tray()
    next_change = 0.0
    while True:
        cfg = config.load()
        now = time.monotonic()
        if now >= next_change:
            if control.videos():
                try:
                    control.next_aerial()
                except (RuntimeError, OSError, FileNotFoundError) as error:
                    control.notify("Aerials", str(error))
            next_change = now + max(1, int(cfg["cycle_minutes"])) * 60
        if cfg["auto_pause"] and control.videos():
            player.update_covered(config.paths()["state"], float(cfg["covered_threshold"]))
        time.sleep(2)


def cmd_install(_args: argparse.Namespace) -> None:
    config.ensure()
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
        f"ExecStart={executable} daemon --no-tray",
        "Restart=on-failure",
        "RestartSec=3",
        "[Install]",
        "WantedBy=default.target",
        "",
    ]))
    if shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "--user", "enable", service.name], check=False)
    print(f"Installed optional desktop extras. Menu: {control.KEYBIND}. Open settings with `omarchy-aerials settings`.")


def cmd_uninstall(args: argparse.Namespace) -> None:
    control.uninstall(purge_cache=bool(getattr(args, "purge", False)))
    print("Removed Aerials desktop extras. Cached films kept." if not args.purge else "Removed Aerials desktop extras and cache.")


def cmd_status(_args: argparse.Namespace) -> None:
    cfg = config.load()
    files = control.videos()
    size = sum(file.stat().st_size for file in files)
    players = control.player_status()
    print(json.dumps({
        "running": bool(players) and not all(item.get("paused") for item in players),
        "cached": len(files),
        "cache_gb": round(size / 1024**3, 2),
        "quality": cfg["quality"],
        "wanted": len(cfg.get("wanted") or []),
        "cache_target": cfg["cache_count"],
        "cycle_minutes": cfg["cycle_minutes"],
        "favorites": len(control.favorites()),
        "players": players,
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
    sync = commands.add_parser("sync", help="download selected aerials from the Apple catalog")
    sync.add_argument("--count", type=int, help="opt-in random fill to this many files; 0 downloads every catalog item")
    sync.add_argument("--name", action="append", default=[], help="download every film whose name matches (repeatable)")
    sync.add_argument("--id", action="append", default=[], dest="ids", help="download this catalog id (repeatable)")
    sync.add_argument("--refresh", action="store_true", help="force catalog refresh")
    sync.set_defaults(func=cmd_sync)

    listing = commands.add_parser("catalog", help="list Apple TV aerials by name")
    listing.add_argument("query", nargs="?", help="optional name filter")
    listing.add_argument("--refresh", action="store_true")
    listing.set_defaults(func=cmd_catalog)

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

    daemon = commands.add_parser("daemon", help="cycle aerials in the background")
    daemon.add_argument("--no-tray", action="store_true", help="skip the Ayatana tray; the shell plugin owns controls")
    daemon.set_defaults(func=cmd_daemon)

    uninstall = commands.add_parser("uninstall", help="remove keybind, menu entry, user service, and PATH wrapper")
    uninstall.add_argument("--purge", action="store_true", help="also delete cached films")
    uninstall.set_defaults(func=cmd_uninstall)

    for name, function in (
        ("install", cmd_install),
        ("status", cmd_status),
        ("favorite", cmd_favorite),
        ("menu", cmd_menu),
        ("tray", cmd_tray),
        ("settings", cmd_settings),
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
