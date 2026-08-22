from __future__ import annotations

import json
import os
import random
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from . import catalog, config, player

FREQUENCIES = (1, 5, 10, 15, 30, 60)
HISTORY_LIMIT = 50
KEYBIND = "SUPER + ALT + A"


def videos() -> list[Path]:
    return sorted((config.paths()["cache"] / "videos").glob("*.mov"))


def names() -> dict[str, str]:
    result: dict[str, str] = {}
    for item in catalog.load(config.paths()["cache"]):
        ident = str(item.get("id") or item.get("shotID") or "")
        if ident:
            result[ident] = str(item.get("accessibilityLabel") or item.get("localizedNameKey") or ident)
    return result


def label_for(path: Path) -> str:
    return names().get(path.stem, path.stem)


def current_ids() -> list[str]:
    pidfile = config.paths()["state"] / "players.json"
    if not pidfile.exists():
        return []
    records = json.loads(pidfile.read_text()).get("players", [])
    return [Path(item["video"]).stem for item in records]


def favorites() -> set[str]:
    file = config.paths()["state"] / "favorites.json"
    return set(json.loads(file.read_text())) if file.exists() else set()


def save_favorites(values: set[str]) -> None:
    config.paths()["state"].mkdir(parents=True, exist_ok=True)
    (config.paths()["state"] / "favorites.json").write_text(json.dumps(sorted(values)))


def history() -> list[list[str]]:
    file = config.paths()["state"] / "history.json"
    if not file.exists():
        return []
    data = json.loads(file.read_text())
    return data if isinstance(data, list) else data.get("stack", [])


def save_history(stack: list[list[str]]) -> None:
    config.paths()["state"].mkdir(parents=True, exist_ok=True)
    (config.paths()["state"] / "history.json").write_text(json.dumps({"stack": stack[-HISTORY_LIMIT:]}))


def notify(title: str, body: str = "") -> None:
    if shutil.which("omarchy-notification-send"):
        subprocess.Popen(["omarchy-notification-send", "-u", "low", title, body or title], start_new_session=True)


def pick(prompt: str, options: list[str]) -> str | None:
    if not options:
        return None
    binary = shutil.which("omarchy-menu-select")
    if not binary:
        raise RuntimeError("omarchy-menu-select is required for the control menu")
    result = subprocess.run([binary, prompt, *options], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    choice = result.stdout.strip()
    if "\t" in choice:
        return choice.split("\t")[-1]
    return choice


def filtered_videos(location: str = "", favorites_only: bool = False) -> list[Path]:
    choices = videos()
    if not (location or favorites_only):
        return choices
    assets = {str(item.get("id") or item.get("shotID")): item for item in catalog.load(config.paths()["cache"])}
    liked = favorites()
    return [
        file
        for file in choices
        if (not favorites_only or file.stem in liked)
        and (not location or location.lower() in str(assets.get(file.stem, {})).lower() or location.lower() in label_for(file).lower())
    ]


def play_files(files: list[Path]) -> None:
    if not files:
        raise RuntimeError("No cached aerials. Run `omarchy-aerials sync` first.")
    cfg, state = config.load(), config.paths()["state"]
    records = player.play(files, state, cfg["hardware_decode"], cfg["per_monitor"])
    stack = history()
    ids = [Path(item["video"]).stem for item in records]
    if not stack or stack[-1] != ids:
        stack.append(ids)
        save_history(stack)


def next_aerial(location: str = "", favorites_only: bool = False) -> None:
    cfg = config.load()
    location = location or str(cfg.get("location") or "")
    choices = filtered_videos(location, favorites_only)
    playing = set(current_ids())
    pool = [file for file in choices if file.stem not in playing] or choices
    random.shuffle(pool)
    play_files(pool)


def previous_aerial() -> None:
    stack = history()
    if len(stack) < 2:
        raise RuntimeError("No previous aerial.")
    stack.pop()
    save_history(stack)
    files = []
    directory = config.paths()["cache"] / "videos"
    for ident in stack[-1]:
        matches = list(directory.glob(f"{ident}.*"))
        if matches:
            files.append(matches[0])
    play_files(files)


def select_aerial(ident: str | None = None, favorites_only: bool = False) -> None:
    choices = filtered_videos(favorites_only=favorites_only)
    if ident:
        match = next((file for file in choices if file.stem == ident), None)
        if match is None:
            raise RuntimeError(f"Aerial not found: {ident}")
        play_files([match])
        return
    options = [f"󰔎\t{label_for(file)}\t{file.stem}" for file in choices]
    picked = pick("Play favorite" if favorites_only else "Select aerial", options)
    if picked:
        select_aerial(picked, favorites_only=favorites_only)


def pause() -> None:
    player.set_paused(config.paths()["state"], True)


def start() -> None:
    state = config.paths()["state"]
    pidfile = state / "players.json"
    if pidfile.exists():
        records = json.loads(pidfile.read_text()).get("players", [])
        if records:
            player.set_paused(state, False)
            return
    next_aerial()


def set_frequency(minutes: int | None = None) -> None:
    if minutes is None:
        options = [f"󰔎\t{n} minute{'s' if n != 1 else ''}\t{n}" for n in FREQUENCIES]
        picked = pick("Change frequency", options)
        if not picked:
            return
        minutes = int(picked)
    if minutes not in FREQUENCIES:
        raise RuntimeError(f"Frequency must be one of {', '.join(map(str, FREQUENCIES))}")
    config.save({"cycle_minutes": minutes})
    notify("Aerials", f"Changes every {minutes} minute{'s' if minutes != 1 else ''}")


def save_favorite() -> None:
    ids = set(current_ids())
    if not ids:
        raise RuntimeError("No aerial is currently playing.")
    liked = favorites()
    if ids <= liked:
        liked -= ids
        action = "Removed from favorites"
    else:
        liked |= ids
        action = "Saved to favorites"
    save_favorites(liked)
    notify("Aerials", f"{action}: {', '.join(label_for(Path(ident)) for ident in sorted(ids))}")


def play_favorite() -> None:
    if not favorites():
        raise RuntimeError("No favorites saved yet.")
    select_aerial(favorites_only=True)


MENU_ACTIONS = (
    ("Next", next_aerial),
    ("Previous", previous_aerial),
    ("Pause", pause),
    ("Start", start),
    ("Select", select_aerial),
    ("Change frequency", set_frequency),
    ("Save favorite", save_favorite),
    ("Play favorite", play_favorite),
)


def guarded(action):
    def run() -> None:
        try:
            action()
        except (RuntimeError, OSError) as error:
            notify("Aerials", str(error))

    return run


def run_menu() -> None:
    options = [f"󰔎\t{label}\t{label}" for label, _ in MENU_ACTIONS]
    picked = pick("Aerials", options)
    for label, action in MENU_ACTIONS:
        if picked == label:
            action()
            return


def install_keybind() -> None:
    path = Path.home() / ".config/hypr/bindings.lua"
    path.parent.mkdir(parents=True, exist_ok=True)
    marker = "omarchy-aerials:keybind"
    block = (
        f"\n-- {marker}\n"
        f'o.bind("{KEYBIND}", "Aerials", "omarchy-aerials menu")\n'
    )
    text = path.read_text() if path.exists() else ""
    if marker in text or "omarchy-aerials menu" in text:
        return
    path.write_text(text.rstrip() + block)


def install_menu_entry() -> None:
    path = Path.home() / ".config/omarchy/extensions/omarchy-menu.jsonc"
    path.parent.mkdir(parents=True, exist_ok=True)
    snippet = (
        '  "aerials": {\n'
        '    "icon": "󰔎",\n'
        '    "label": "Aerials",\n'
        '    "action": "omarchy-aerials menu",\n'
        '    "aliases": ["aerials", "wallpaper"],\n'
        '    "description": "Apple TV aerial wallpapers"\n'
        "  }"
    )
    text = path.read_text() if path.exists() else "{\n}\n"
    if '"aerials"' in text:
        return
    closing = text.rfind("}")
    if closing == -1:
        path.write_text("{\n" + snippet + "\n}\n")
        return
    before = text[:closing].rstrip()
    stripped = "\n".join(line for line in before.splitlines() if not line.lstrip().startswith("//")).rstrip()
    if stripped.endswith("}") or stripped.endswith("]") or stripped.endswith('"') or stripped.endswith(","):
        if not stripped.endswith(",") and not stripped.endswith("{"):
            before = before + ","
    elif not stripped.endswith("{"):
        before = before + ","
    path.write_text(before + "\n" + snippet + "\n}\n")


def tray_pidfile() -> Path:
    return config.paths()["state"] / "tray.pid"


def tray_running() -> bool:
    file = tray_pidfile()
    if not file.exists():
        return False
    try:
        os.kill(int(file.read_text().strip()), 0)
        return True
    except (ValueError, OSError):
        return False


def tray_command() -> tuple[list[str], dict[str, str]]:
    env = os.environ.copy()
    package_root = Path(__file__).resolve().parent.parent
    env["PYTHONPATH"] = str(package_root) + os.pathsep + env.get("PYTHONPATH", "")
    python = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    return [python, "-m", "omarchy_aerials.tray"], env


def ensure_tray() -> None:
    if tray_running() or not os.environ.get("WAYLAND_DISPLAY", os.environ.get("DISPLAY")):
        return
    command, env = tray_command()
    process = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    config.paths()["state"].mkdir(parents=True, exist_ok=True)
    tray_pidfile().write_text(str(process.pid))
