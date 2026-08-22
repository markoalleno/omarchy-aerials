#!/usr/bin/env bash
set -euo pipefail

if ! command -v mpvpaper >/dev/null; then
  if command -v yay >/dev/null; then
    yay -S --needed --noconfirm mpvpaper
  else
    echo "Install mpvpaper first (on Omarchy: yay -S mpvpaper)." >&2
    exit 1
  fi
fi

data_home="${XDG_DATA_HOME:-${HOME}/.local/share}"
bin_home="${HOME}/.local/bin"
venv="${data_home}/omarchy-aerials/venv"
python -m venv "${venv}"
"${venv}/bin/python" -m pip install --quiet --upgrade .
mkdir -p "${bin_home}"
ln -sfn "${venv}/bin/omarchy-aerials" "${bin_home}/omarchy-aerials"
"${bin_home}/omarchy-aerials" install

echo "Ready. Download the default 100 aerials with: omarchy-aerials sync"
