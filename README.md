# Omarchy Aerials

Apple TV-style 4K aerial wallpapers for Omarchy, Hyprland, and Wayland. It downloads Apple's public Aerial catalog, keeps a local cache, and drives one lightweight `mpvpaper` process per monitor with hardware decoding.

## Quick start

```bash
git clone https://github.com/markoalleno/omarchy-aerials.git
cd omarchy-aerials
./install.sh
omarchy-aerials sync       # downloads 100 videos by default; this is large
omarchy-aerials start
```

Requirements: Omarchy/Arch Linux, Python 3.9+, Hyprland, `mpvpaper`, and `mpv`. The installer can install `mpvpaper` through `yay`.

## Commands

```text
omarchy-aerials sync [--count N] [--refresh]  Fill/refresh the local cache
omarchy-aerials next                          Pick new videos for all monitors
omarchy-aerials next --location Hawaii        Filter by catalog metadata
omarchy-aerials next --favorites              Play only favorites
omarchy-aerials favorite                      Toggle current videos as favorites
omarchy-aerials menu                          Open the Rofi control menu
omarchy-aerials pause | resume | stop         Control playback
omarchy-aerials daemon                        Cycle continuously
omarchy-aerials status                        Show cache/player state
omarchy-aerials waybar                        Emit Waybar JSON
omarchy-aerials config                        Print/create the config path
omarchy-aerials install                       Install and enable user service
```

`--count 0` means every video in the catalog. Downloads are atomic and existing files are skipped.

## Configuration

Edit `~/.config/omarchy-aerials/config.toml`:

```toml
quality = '4k-sdr'        # 4k-sdr, 4k-hdr, or 1080p
cache_count = 100         # 0 = all available videos
max_cache_gb = 0          # 0 = unlimited disk space
cycle_minutes = 15
per_monitor = true
auto_pause = true
covered_threshold = 0.9
hardware_decode = 'auto-safe'
source = 'apple-tvos26'
location = ''             # optional persistent metadata filter
```

The default is the highest broadly compatible 4K SDR version; 4K HDR is used as fallback. Set `quality = '4k-hdr'` to prefer HDR.

## Omarchy integration

Add a keybind to `~/.config/hypr/bindings.conf`:

```ini
bind = SUPER CTRL, A, exec, omarchy-aerials next
```

Add a compact Waybar module:

```json
"custom/aerials": {
  "exec": "omarchy-aerials waybar",
  "return-type": "json",
  "interval": 5,
  "format": "󰔎",
  "tooltip": "Next aerial",
  "on-click": "omarchy-aerials menu",
  "on-click-right": "omarchy-aerials next"
}
```

## Design notes

- No background framework or database; only Python's standard library.
- `mpvpaper` renders directly on Wayland with mpv hardware decoding.
- XDG config/cache/state directories are respected.
- Each monitor can receive a different randomly chosen aerial.
- The Apple catalog is refreshed explicitly so normal startup makes no network request.

Apple and Apple TV are trademarks of Apple Inc. This project is unofficial, is not affiliated with Apple, and downloads media from URLs published in Apple's Aerial catalog. Videos remain subject to Apple's terms. Aerial catalog endpoint discovery is informed by the open-source [Aerial](https://github.com/AerialScreensaver/Aerial) project.
