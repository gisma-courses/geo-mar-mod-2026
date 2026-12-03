#!/usr/bin/env bash
set -euo pipefail

paket=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  echo 'Dieser Starter braucht Linux x86-64. Unter Windows bitte das Ubuntu-Terminal in WSL 2 öffnen.' >&2
  exit 2
fi
if [[ $# -gt 2 ]]; then
  echo 'Aufruf: bash runtime-einrichten.sh [Pfad zu Micromamba] [neuer Installationsordner]' >&2
  exit 2
fi
prefix=${2:-"${MARBURG_SOLVER_PREFIX:-$HOME/.local/share/marburg/itzi-26.6}"}
if [[ ! -x "$prefix/bin/grass" || ! -x "$prefix/bin/itzi" ]]; then
  if [[ -e "$prefix" ]]; then
    printf 'Unter %s liegt eine unvollständige Einrichtung. Ordner zuerst umbenennen oder einen anderen Installationspfad wählen.\n' "$prefix" >&2
    exit 2
  fi
  mkdir -p "$(dirname -- "$prefix")"
  mamba=${1:-}
  if [[ -z "$mamba" ]]; then
    temp=$(mktemp -d)
    trap 'rm -rf -- "$temp"' EXIT
    archiv="$paket/runtime/micromamba-2.3.3-linux-64.tar.bz2"
    if [[ ! -f "$archiv" ]]; then
      archiv="$temp/micromamba.tar.bz2"
      curl -fsSL --retry 2 --max-time 240 https://micro.mamba.pm/api/micromamba/linux-64/2.3.3 -o "$archiv"
    fi
    printf '%s  %s\n' e7274528ceb9c20d048a428d6c22d7e02e268f8ffb762c4c365422347c8b8ba2 "$archiv" | sha256sum --check --status
    tar -xjf "$archiv" -C "$temp" bin/micromamba
    mamba="$temp/bin/micromamba"
  fi
  export MAMBA_ROOT_PREFIX=${MAMBA_ROOT_PREFIX:-"$HOME/.cache/marburg-mamba"}
  export MAMBA_NO_LOW_SPEED_LIMIT=${MAMBA_NO_LOW_SPEED_LIMIT:-1}
  "$mamba" create --yes --prefix "$prefix" --file "$paket/runtime/conda-linux-64.explicit.txt"
  "$prefix/bin/python" -m pip install --no-deps -r "$paket/runtime/pip-pins.txt"
fi
if [[ $("$prefix/bin/grass" --config version) != 8.5.0 || $("$prefix/bin/itzi" version) != 26.6 ]]; then
  printf 'Unter %s wurden GRASS 8.5.0 und Itzï 26.6 erwartet.\n' "$prefix" >&2
  exit 2
fi
printf 'Bereit: GRASS 8.5.0 und Itzï 26.6 unter %s\n' "$prefix"
