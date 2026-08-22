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
            cfg[key] = value
    return cfg


def ensure() -> Path:
    p = paths()
    for directory in p.values():
        directory.mkdir(parents=True, exist_ok=True)
    file = p["config"] / "config.toml"
    if not file.exists():
        rows = [
            "# Omarchy Aerials — 0 means unlimited.",
            *[f'{key} = {str(value).lower() if isinstance(value, bool) else repr(value)}' for key, value in DEFAULTS.items()],
            "",
        ]
        file.write_text("\n".join(rows))
    return file
