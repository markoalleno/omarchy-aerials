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

Requirements: Omarchy/Arch Linux, Python 3.9+, Hyprland, `mpvpaper`, and `mpv`. The installer can install `mpvpaper` through `yay`. `libayatana-appindicator` is used for the tray.

The installer also:

- Enables a systemd user service (`omarchy-aerials.service`)
- Adds the **SUPER + ALT + A** keybind
- Adds an **Aerials** row to the Omarchy menu
- Starts a tray icon in `omarchy.tray`

## Controls

| Action | How |
|---|---|
| Menu | SUPER + ALT + A, tray click, or `omarchy-aerials menu` |
| Next / Previous | Menu, tray, or `omarchy-aerials next` / `previous` |
| Pause / Start | Menu, tray, or `omarchy-aerials pause` / `start` |
| Select | Pick a cached aerial by name |
| Change frequency | 1 / 5 / 10 / 15 / 30 / 60 minutes |
| Save favorite | Toggle the current aerial |
| Play favorite | Pick from saved favorites |

## Commands

```text
omarchy-aerials sync [--count N] [--refresh]  Fill/refresh the local cache
omarchy-aerials next                          Play a new random aerial
omarchy-aerials previous                      Play the previous aerial
omarchy-aerials start                         Resume or start playback
omarchy-aerials pause | resume | stop         Control playback
omarchy-aerials select [--id ID]              Pick a cached aerial
omarchy-aerials frequency [1|5|10|15|30|60]   Change cycle length
omarchy-aerials favorite                      Save or remove the current favorite
omarchy-aerials menu                          Open the control menu
omarchy-aerials tray                          Run the StatusNotifier tray icon
omarchy-aerials daemon                        Cycle continuously (starts the tray)
omarchy-aerials status                        Show cache/player state
omarchy-aerials config                        Print/create the config path
omarchy-aerials install                       Install service, keybind, and menu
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

## Design notes

- No background framework or database; only Python's standard library plus Ayatana AppIndicator for the tray.
- `mpvpaper` renders directly on Wayland with mpv hardware decoding.
- XDG config/cache/state directories are respected.
- Each monitor can receive a different randomly chosen aerial.
- The Apple catalog is refreshed explicitly so normal startup makes no network request.
- Apple's Aerial CDN is signed by Apple Root CA; that root is bundled so Linux can verify downloads.

Apple and Apple TV are trademarks of Apple Inc. This project is unofficial, is not affiliated with Apple, and downloads media from URLs published in Apple's Aerial catalog. Videos remain subject to Apple's terms. Aerial catalog endpoint discovery is informed by the open-source [Aerial](https://github.com/AerialScreensaver/Aerial) project.
