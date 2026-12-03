#!/usr/bin/env bash
# One consciously selected step; no implicit end-to-end automation.
set -euo pipefail
directory=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ ${1:-} == qgis ]]; then
  shift
  exec env QT_QPA_PLATFORM=offscreen /usr/bin/python3 "$directory/qgis_projekt.py" "$@"
fi
if [[ ${1:-} == lauf || ${1:-} == abnahme ]]; then
  solver_prefix=${MARBURG_SOLVER_PREFIX:-"$HOME/.local/share/marburg/itzi-26.6"}
  if [[ ! -x "$solver_prefix/bin/grass" || ! -x "$solver_prefix/bin/itzi" ]]; then
    printf 'GRASS/Itzï fehlt unter %s. Schritte zur Installation: itzi-start.qmd\n' "$solver_prefix" >&2
    exit 2
  fi
  exec /usr/bin/python3 "$directory/werkzeug.py" "$@" --grass "$solver_prefix/bin/grass" --itzi "$solver_prefix/bin/itzi"
fi
exec /usr/bin/python3 "$directory/werkzeug.py" "$@"
