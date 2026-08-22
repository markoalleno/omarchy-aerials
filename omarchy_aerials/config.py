from __future__ import annotations

import os
import ast
from pathlib import Path

DEFAULTS = {
    "quality": "4k-sdr",
    "cache_count": 100,
    "max_cache_gb": 0,
    "cycle_minutes": 15,
    "per_monitor": True,
    "auto_pause": True,
    "covered_threshold": 0.90,
    "hardware_decode": "auto-safe",
    "source": "apple-tvos26",
    "location": "",
    "wanted": [],
}


def paths() -> dict[str, Path]:
    config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "omarchy-aerials"
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "omarchy-aerials"
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "omarchy-aerials"
    return {"config": config, "cache": cache, "state": state}


def load() -> dict:
    cfg = DEFAULTS.copy()
    file = paths()["config"] / "config.toml"
    if file.exists():
        for raw in file.read_text().splitlines():
            row = raw.split("#", 1)[0].strip()
            if not row or "=" not in row:
                continue
            key, raw_value = (part.strip() for part in row.split("=", 1))
            if key not in DEFAULTS:
                continue
            if raw_value.lower() in ("true", "false"):
                value = raw_value.lower() == "true"
            else:
                value = ast.literal_eval(raw_value)
            if key == "wanted":
                if isinstance(value, str):
                    value = [value] if value else []
                value = [str(item) for item in value]
            cfg[key] = value
    return cfg


def dump(cfg: dict) -> str:
    rows = [
        "# Omarchy Aerials — 0 means unlimited. wanted is the named films to cache.",
        *[f"{key} = {str(value).lower() if isinstance(value, bool) else repr(value)}" for key, value in cfg.items()],
        "",
    ]
    return "\n".join(rows)


def ensure() -> Path:
    p = paths()
    for directory in p.values():
        directory.mkdir(parents=True, exist_ok=True)
    file = p["config"] / "config.toml"
    if not file.exists():
        file.write_text(dump(DEFAULTS))
    return file


def save(updates: dict) -> Path:
    cfg = load()
    cfg.update(updates)
    file = ensure()
    file.write_text(dump(cfg))
    return file
