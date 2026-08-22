from __future__ import annotations

import io
import json
import random
import shutil
import ssl
import tarfile
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

SOURCES = {
    "apple-tvos26": "https://sylvan.apple.com/itunes-assets/Aerials126/v4/82/2e/34/822e344c-f5d2-878c-3d56-508d5b09ed61/resources-26-0-1.tar",
    "apple-tvos18": "https://sylvan.apple.com/itunes-assets/Aerials126/v4/c0/45/d9/c045d9d0-9606-1535-62fe-189edb4f79eb/resources-atv-23J-2.tar",
    "apple-classic": "https://sylvan.apple.com/Aerials/resources-13.tar",
}

CATEGORIES = {
    "A33A55D9-EDEA-4596-A850-6C10B54FBBB5": "Landscape",
    "A33A55D9-EDEA-4596-A850-6C10B54FBBB6": "Landscape",
    "A33A55D9-EDEA-4596-A850-6C10B54FBBB7": "Landscape",
    "A33A55D9-EDEA-4596-A850-6C10B54FBBB8": "Landscape",
    "A33A55D9-EDEA-4596-A850-6C10B54FBBB9": "Landscape",
    "5EF41171-4862-4F93-800C-AD86CE5E6891": "City",
    "55B7C95D-CEAF-4FD8-ADEF-F5BC657D8F6D": "Space",
    "8BE8B524-6EAE-43F5-A3E8-01DCFA1BCD4B": "Underwater",
}


def ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    root = Path(__file__).with_name("certs") / "apple-root-ca.pem"
    if root.exists():
        ctx.load_verify_locations(str(root))
    return ctx


def open_url(request: urllib.request.Request, timeout: int = 60):
    return urllib.request.urlopen(request, timeout=timeout, context=ssl_context())


def refresh(cache: Path, source: str) -> list[dict]:
    url = SOURCES.get(source, source)
    request = urllib.request.Request(url, headers={"User-Agent": "omarchy-aerials/0.1"})
    with open_url(request, timeout=60) as response:
        payload = response.read()
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        member = next(m for m in archive.getmembers() if m.name.lstrip("./") == "entries.json")
        handle = archive.extractfile(member)
        if handle is None:
            raise RuntimeError("Apple catalog did not contain entries.json")
        data = json.load(handle)
    assets = data.get("assets", data if isinstance(data, list) else [])
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "catalog.json").write_text(json.dumps(assets, separators=(",", ":")))
    return assets


def load(cache: Path) -> list[dict]:
    file = cache / "catalog.json"
    return json.loads(file.read_text()) if file.exists() else []


def choose_url(asset: dict, quality: str) -> str | None:
    candidates = [(key, value) for key, value in asset.items() if key.lower().startswith("url-") and value]
    quality = quality.lower()
    preferences = {
        "4k-sdr": ("4k-sdr", "4k-hdr", "4k", "1080-sdr", "1080"),
        "4k-hdr": ("4k-hdr", "4k-sdr", "4k", "1080-hdr", "1080"),
        "1080p": ("1080-sdr", "1080", "4k-sdr", "4k"),
    }.get(quality, (quality, "4k-sdr", "4k", "1080"))
    for wanted in preferences:
        matches = [(k, v) for k, v in candidates if wanted in k.lower()]
        if matches:
            return sorted(matches, key=lambda item: ("240fps" in item[0].lower(), item[0]))[0][1]
    return candidates[0][1] if candidates else None


def film_id(asset: dict) -> str:
    return str(asset.get("id") or asset.get("shotID") or "")


def film_name(asset: dict) -> str:
    return str(asset.get("accessibilityLabel") or asset.get("localizedNameKey") or "Aerial")


def film_category(asset: dict) -> str:
    for ident in asset.get("categories") or []:
        if ident in CATEGORIES:
            return CATEGORIES[ident]
    return "Other"


def films(assets: list[dict], quality: str) -> list[dict]:
    result = []
    counts: dict[str, int] = {}
    for asset in assets:
        url = choose_url(asset, quality)
        ident = film_id(asset)
        if not url or not ident:
            continue
        name = film_name(asset)
        counts[name] = counts.get(name, 0) + 1
        result.append({
            "id": ident,
            "name": name,
            "url": url,
            "category": film_category(asset),
            "shot": str(asset.get("shotID") or ident),
            "order": int(asset.get("preferredOrder") or 0),
        })
    duplicates = {name for name, count in counts.items() if count > 1}
    for item in result:
        item["label"] = f'{item["name"]}  ·  {item["shot"]}' if item["name"] in duplicates else item["name"]
    result.sort(key=lambda item: (item["category"], item["name"].lower(), item["order"], item["shot"]))
    return result


def downloadable(assets: list[dict], quality: str) -> list[dict]:
    result = films(assets, quality)
    random.shuffle(result)
    return result


def select(items: list[dict], names: list[str] | None = None, ids: list[str] | None = None) -> list[dict]:
    chosen: list[dict] = []
    seen: set[str] = set()
    wanted_ids = {str(ident) for ident in ids or [] if ident}
    for item in items:
        if item["id"] in wanted_ids and item["id"] not in seen:
            chosen.append(item)
            seen.add(item["id"])
    for raw in names or []:
        needle = raw.strip().lower()
        if not needle:
            continue
        exact = [item for item in items if item["name"].lower() == needle]
        pool = exact or [item for item in items if needle in item["name"].lower() or needle in item["label"].lower()]
        for item in pool:
            if item["id"] not in seen:
                chosen.append(item)
                seen.add(item["id"])
    return chosen


def plan_sync(
    items: list[dict],
    cached_ids: set[str],
    wanted: list[str],
    count: int | None = None,
    names: list[str] | None = None,
    ids: list[str] | None = None,
) -> tuple[list[dict], list[str], str]:
    """Return (pending downloads, ids to add to wanted, mode)."""
    if names or ids:
        chosen = select(items, names=names, ids=ids)
        if not chosen:
            raise RuntimeError("No catalog matches for the given name or id.")
        extra = [item["id"] for item in chosen]
        pending = [item for item in chosen if item["id"] not in cached_ids]
        return pending, extra, "named"
    if wanted:
        wanted_set = set(wanted)
        pending = [item for item in items if item["id"] in wanted_set and item["id"] not in cached_ids]
        return pending, [], "wanted"
    if count is not None:
        shuffled = list(items)
        random.shuffle(shuffled)
        pending = [item for item in shuffled if item["id"] not in cached_ids]
        if count != 0:
            pending = pending[: max(0, count - len(cached_ids))]
        return pending, [], "count"
    return [], [], "none"


def download(item: dict, destination: Path) -> Path:
    suffix = Path(urlparse(item["url"]).path).suffix or ".mov"
    target = destination / f'{item["id"]}{suffix}'
    if target.exists():
        return target
    partial = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(item["url"], headers={"User-Agent": "omarchy-aerials/0.1"})
    with open_url(request, timeout=120) as source, partial.open("wb") as output:
        shutil.copyfileobj(source, output, length=1024 * 1024)
    partial.replace(target)
    return target

