#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-}"

find_gi_python() {
  local c
  for c in python3 /usr/bin/python3 python3.14 python3.13 python3.12 python3.11; do
    command -v "$c" >/dev/null 2>&1 || continue
    "$c" -c 'import gi' 2>/dev/null || continue
    echo "$c"
    return 0
  done
  echo "python3"
}

install_cli() {
  local bin_home="${HOME}/.local/bin"
  local python_bin
  mkdir -p "${bin_home}"
  python_bin="$(find_gi_python)"
  cat > "${bin_home}/omarchy-aerials" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${ROOT}\${PYTHONPATH:+:\$PYTHONPATH}"
exec ${python_bin} -m omarchy_aerials "\$@"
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
