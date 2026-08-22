#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${ROOT}${PYTHONPATH:+:$PYTHONPATH}"

if python3 -m omarchy_aerials uninstall "$@"; then
  :
else
  echo "Could not run the Python uninstaller; removing the PATH wrapper only." >&2
  rm -f "${HOME}/.local/bin/omarchy-aerials"
fi

echo "If this was installed as an Omarchy plugin, also run:"
echo "  omarchy plugin remove io.github.markoalleno.aerials"
