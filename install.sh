#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-}"

install_cli() {
  local bin_home="${HOME}/.local/bin"
  mkdir -p "${bin_home}"
  cat > "${bin_home}/omarchy-aerials" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${ROOT}\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m omarchy_aerials "\$@"
EOF
  chmod +x "${bin_home}/omarchy-aerials"
}

if [[ "${MODE}" == "--cli" ]]; then
  install_cli
  exit 0
fi

if ! command -v mpvpaper >/dev/null; then
  echo "Install mpvpaper first." >&2
  echo "  omarchy pkg aur add mpvpaper" >&2
  echo "  # or: yay -S mpvpaper" >&2
  exit 1
fi

install_cli

if [[ "${MODE}" == "--desktop" ]]; then
  "${HOME}/.local/bin/omarchy-aerials" install
fi

echo "Ready. Open settings and pick named films to download:"
echo "  omarchy-aerials settings"
echo "  omarchy-aerials start"
if [[ "${MODE}" != "--desktop" ]]; then
  echo "Optional keybind, Omarchy menu row, and user service:"
  echo "  ./install.sh --desktop"
fi
