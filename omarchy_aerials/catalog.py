from __future__ import annotations

import io
import ipaddress
import json
import random
import re
import shutil
import socket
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

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
ALLOWED_SUFFIXES = {".mov", ".mp4", ".m4v"}
MAX_CATALOG_BYTES = 32 * 1024 * 1024
MAX_ENTRIES_BYTES = 8 * 1024 * 1024
MAX_VIDEO_BYTES = 4 * 1024 * 1024 * 1024
MAX_LABEL = 200


class CacheLimitReached(RuntimeError):
    pass


def ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    root = Path(__file__).with_name("certs") / "apple-root-ca.pem"
    if root.exists():
        ctx.load_verify_locations(str(root))
    return ctx


def display_text(raw: object, fallback: str = "Aerial") -> str:
    text = "".join(" " if ord(ch) < 32 else ch for ch in str(raw or ""))
    text = text.replace("<", "").replace(">", "").replace("&", "")
    text = " ".join(text.split())
    return text[:MAX_LABEL] if text else fallback


def safe_id(raw: object) -> str | None:
    ident = str(raw or "").strip()
    if not ident or ".." in ident or "/" in ident or "\\" in ident:
        return None
    if not SAFE_ID.match(ident):
        return None
    return ident


def media_suffix(url: str) -> str:
    suffix = Path(urlparse(url).path).suffix.lower()
    return suffix if suffix in ALLOWED_SUFFIXES else ".mov"


def contained_file(directory: Path, name: str) -> Path:
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    target = (directory / name).resolve()
    if not target.is_relative_to(directory):
        raise RuntimeError("refusing to write outside the cache")
    return target


def _host_allowed(host: str) -> bool:
    host = host.lower().rstrip(".")
    if not host or host == "apple.com" or host.endswith(".apple.com"):
        return bool(host)
    return False


def _address_public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise RuntimeError(f"could not resolve {host}") from error
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False
    return True


def check_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise RuntimeError("only https Apple catalog URLs are allowed")
    if parsed.port not in (None, 443) or not _host_allowed(host):
        raise RuntimeError(f"refusing non-Apple download host: {host or url}")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise RuntimeError("refusing raw IP download hosts")
    if not _address_public(host):
        raise RuntimeError(f"refusing private-network download host: {host}")
    return url


class _RestrictedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl_context()),
        _RestrictedRedirects(),
    )


def open_url(request: urllib.request.Request, timeout: int = 60):
    check_url(request.full_url)
    return _opener().open(request, timeout=timeout)


def read_limited(response, max_bytes: int) -> bytes:
    headers = getattr(response, "headers", None)
    length = headers.get("Content-Length") if headers is not None else None
    if length is not None:
        try:
            if int(length) > max_bytes:
                raise RuntimeError("remote file is larger than the allowed limit")
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = response.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise RuntimeError("remote file exceeded the allowed limit")
        chunks.append(chunk)
    return b"".join(chunks)


def copy_limited(response, output, max_bytes: int) -> int:
    headers = getattr(response, "headers", None)
    length = headers.get("Content-Length") if headers is not None else None
    if length is not None:
        try:
            if int(length) > max_bytes:
                raise RuntimeError("remote file is larger than the allowed limit")
        except ValueError:
            pass
    total = 0
    while True:
        chunk = response.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise RuntimeError("remote file exceeded the allowed limit")
        output.write(chunk)
    return total


def catalog_entry_member(member: tarfile.TarInfo) -> bool:
    path = Path(member.name)
    if path.name != "entries.json":
        return False
    if member.issym() or member.islnk() or path.is_absolute() or ".." in path.parts:
        raise RuntimeError("catalog archive member is unsafe")
    if not member.isreg():
        return False
    if member.size < 2 or member.size > MAX_ENTRIES_BYTES:
        raise RuntimeError("catalog entries.json is an unsafe size")
    return True


def entries_from_tar(payload: bytes) -> list[dict]:
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        member = next((item for item in archive.getmembers() if catalog_entry_member(item)), None)
        if member is None:
            raise RuntimeError("Apple catalog did not contain entries.json")
        handle = archive.extractfile(member)
        if handle is None:
            raise RuntimeError("Apple catalog did not contain entries.json")
        data = json.loads(read_limited(handle, MAX_ENTRIES_BYTES))
    if isinstance(data, dict):
        assets = data.get("assets", [])
    elif isinstance(data, list):
        assets = data
    else:
        raise RuntimeError("Apple catalog entries.json is not an object")
    if not isinstance(assets, list):
        raise RuntimeError("Apple catalog assets list is invalid")
    return assets


def refresh(cache: Path, source: str) -> list[dict]:
    url = SOURCES.get(source) or ""
    if not url:
        raise RuntimeError("unknown Apple catalog source")
    request = urllib.request.Request(url, headers={"User-Agent": "omarchy-aerials/0.4"})
    with open_url(request, timeout=60) as response:
        payload = read_limited(response, MAX_CATALOG_BYTES)
    assets = entries_from_tar(payload)
    cache.mkdir(parents=True, exist_ok=True)
    contained_file(cache, "catalog.json").write_text(json.dumps(assets, separators=(",", ":")))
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
    return safe_id(asset.get("id") or asset.get("shotID")) or ""


def film_name(asset: dict) -> str:
    return display_text(asset.get("accessibilityLabel") or asset.get("localizedNameKey") or "Aerial")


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
            "shot": display_text(asset.get("shotID") or ident, ident),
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


def cache_bytes(directory: Path) -> int:
    return sum(file.stat().st_size for file in directory.glob("*.mov"))


def cache_download_limit(directory: Path, max_cache_gb: float) -> int:
    if max_cache_gb <= 0:
        return MAX_VIDEO_BYTES
    remaining = int(max_cache_gb * 1024**3) - cache_bytes(directory)
    if remaining <= 0:
        raise CacheLimitReached("Storage cap reached.")
    return min(MAX_VIDEO_BYTES, remaining)


def download(item: dict, destination: Path, max_bytes: int = MAX_VIDEO_BYTES) -> Path:
    ident = safe_id(item.get("id"))
    if not ident:
        raise RuntimeError("catalog item has an unsafe id")
    check_url(item["url"])
    target = contained_file(destination, f"{ident}{media_suffix(item['url'])}")
    if target.exists():
        return target
    partial = contained_file(destination, target.name + ".part")
    request = urllib.request.Request(item["url"], headers={"User-Agent": "omarchy-aerials/0.4"})
    try:
        with open_url(request, timeout=120) as source, partial.open("wb") as output:
            copy_limited(source, output, max_bytes)
        partial.replace(target)
    except RuntimeError as error:
        partial.unlink(missing_ok=True)
        if max_bytes < MAX_VIDEO_BYTES and "allowed limit" in str(error):
            raise CacheLimitReached("Storage cap reached.") from error
        raise
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    return target
