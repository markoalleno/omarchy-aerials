# Omarchy Aerials

<p align="center">
  <a href="docs/assets/omarchy-aerials-preview.mp4">
    <img src="docs/assets/omarchy-aerials-preview.gif" alt="Omarchy Aerials — Apple TV aerials as a live Hyprland wallpaper" width="720">
  </a>
  <br>
  <sub>Korea and Japan Night, looping on the desktop. <a href="docs/assets/omarchy-aerials-preview.mp4">Watch the 1080p clip</a>.</sub>
</p>

**Apple TV-style 4K aerials as live wallpaper on [Omarchy](https://omarchy.org).** Hardware-decoded, per-monitor, with a tray, a Super+Alt+A menu, and a cache that fills itself.

This is a **new project**, written from scratch for Omarchy / Hyprland / Wayland. It is **not a fork** of [Aerial for macOS](https://github.com/AerialScreensaver/Aerial). Same public Apple catalog, same films — different codebase, different OS, built around Omarchy instead of ScreenSaverKit.

[Install](#install) · [Controls](#controls) · [Not a fork](#not-a-fork)

## Why this exists

[Aerial](https://github.com/AerialScreensaver/Aerial) is the macOS app that made Apple’s Earth-from-orbit films a desktop fixture. Omarchy Aerials is the Linux rewrite of that idea, aimed at one environment:

- **Omarchy-native controls** — tray icon in `omarchy.tray`, Super+Alt+A, an Aerials row in the Omarchy menu
- **Hyprland wallpaper** — `mpvpaper` on the background layer, VAAPI/Vulkan decode, one process per monitor
- **Tiling-aware** — auto-pauses a display when windows cover ≥90% of it
- **No daemon zoo** — Python stdlib (Ayatana only for the tray), XDG dirs, one systemd user service

## Install

Omarchy / Arch. Needs `mpv`, `mpvpaper`, and Python 3.9+.

```bash
git clone https://github.com/markoalleno/omarchy-aerials.git
cd omarchy-aerials
./install.sh
omarchy-aerials sync    # ~50 GB for the default 100 4K films
omarchy-aerials start
```

`./install.sh` enables the user service, the **Super+Alt+A** keybind, the Omarchy menu entry, and the tray.

`sync` pulls Apple’s catalog and caches **100 4K SDR aerials by default** (about **50 GB**). Existing files are skipped. Every film in the catalog:

```bash
omarchy-aerials sync --count 0
```

## Controls

| | |
|---|---|
| **Menu** | Super+Alt+A, tray click, or `omarchy-aerials menu` |
| **Next / Previous** | Skip through the cache |
| **Pause / Start** | Freeze or resume the current film |
| **Select** | Pick any cached aerial by name |
| **Frequency** | 1 / 5 / 10 / 15 / 30 / 60 minutes |
| **Favorites** | Save the current shot, or play only favorites |

## What you get

- 4K SDR preferred, 4K HDR fallback, 1080p if that’s all there is
- Randomized wallpaper per monitor
- Location filter (`--location Hawaii`) and favorites
- Atomic downloads, Apple Root CA bundled so Linux can verify the CDN
- `omarchy-aerials status` for cache size and player state

Config lives at `~/.config/omarchy-aerials/config.toml`:

```toml
quality = '4k-sdr'        # 4k-sdr, 4k-hdr, or 1080p
cache_count = 100         # 0 = every catalog item
max_cache_gb = 0          # 0 = unlimited
cycle_minutes = 15
per_monitor = true
auto_pause = true
covered_threshold = 0.9
hardware_decode = 'auto-safe'
source = 'apple-tvos26'
location = ''
```

## Commands

```text
omarchy-aerials sync [--count N] [--refresh]
omarchy-aerials next | previous | start | pause | resume | stop
omarchy-aerials select [--id ID]
omarchy-aerials frequency [1|5|10|15|30|60]
omarchy-aerials favorite
omarchy-aerials menu | tray | daemon | status | config | install
```

## Not a fork

[Aerial for macOS](https://github.com/AerialScreensaver/Aerial) is a Swift app + ScreenSaver extension. Omarchy Aerials does not share that repository, that language, or that runtime.

It **reimplements the same job** on Omarchy: fetch Apple’s public Aerial catalog, cache the films, play them as wallpaper. Catalog URL discovery follows what the macOS project documented; the player, cache, tray, and desktop integration are original.

On a Mac, use [Aerial](https://github.com/AerialScreensaver/Aerial). On Omarchy, use this.

## License and credits

MIT. Unofficial. Not affiliated with Apple.

Videos are downloaded from URLs in Apple’s Aerial catalog and remain subject to Apple’s terms. The README preview is a short clip of *Korea and Japan Night* from that catalog.

Catalog endpoint discovery is informed by [Aerial](https://github.com/AerialScreensaver/Aerial).
