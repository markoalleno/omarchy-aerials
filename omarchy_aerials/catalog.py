from __future__ import annotations

import io
import json
import random
import ssl
import tarfile
import urllib.request
from pathlib import Path

SOURCES = {
    "apple-tvos26": "https://sylvan.apple.com/itunes-assets/Aerials126/v4/82/2e/34/822e344c-f5d2-878c-3d56-508d5b09ed61/resources-26-0-1.tar",
    "apple-tvos18": "https://sylvan.apple.com/itunes-assets/Aerials126/v4/c0/45/d9/c045d9d0-9606-1535-62fe-189edb4f79eb/resources-atv-23J-2.tar",
    "apple-classic": "https://sylvan.apple.com/Aerials/resources-13.tar",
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


def downloadable(assets: list[dict], quality: str) -> list[dict]:
    result = []
    for asset in assets:
        url = choose_url(asset, quality)
        if url:
            result.append({"id": asset.get("id") or asset.get("shotID"), "name": asset.get("accessibilityLabel") or asset.get("localizedNameKey") or "Aerial", "url": url})
    random.shuffle(result)
    return result

