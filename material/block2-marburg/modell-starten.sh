#!/usr/bin/env bash
set -euo pipefail

paket=$(cd -- "$(dirname -- "$0")" && pwd)
raster=${1:-5m}
fall=${2:-A}
case "$raster" in
  5m)
    eingaben="$paket"
    config="$paket/fall.json"
    if [[ -f "$paket/vergleich_5m/referenz_5m/case.json" ]]; then
      eingaben="$paket/vergleich_5m/referenz_5m"
    fi
    ;;
  1m)
    eingaben="$paket"
    config="$paket/fall-1m.json"
    if [[ ! -f "$paket/inputs/dgm_1m.tif" ]]; then
      echo 'Der 1-m-Lauf braucht das entpackte Paket marburg-suedviertel-1m-v1.zip.' >&2
      exit 2
    fi
    ;;
  *) echo 'Aufruf: bash modell-starten.sh [5m|1m] [A|B]' >&2; exit 2 ;;
esac
if [[ "$fall" != A && "$fall" != B ]]; then
  echo 'Als zweiten Parameter A oder B wählen.' >&2
  exit 2
fi
if [[ ! -f "$eingaben/case.json" || ! -d "$eingaben/inputs" || ! -f "$config" ]]; then
  echo 'Bitte den Starter aus einem vollständig entpackten Südviertel-Modellpaket aufrufen.' >&2
  exit 2
fi

arbeit=$(mktemp -d "$paket/../itzi-$raster-$fall-XXXXXX")
cp -a "$eingaben/case.json" "$eingaben/inputs" "$arbeit/"
ergebnis="$arbeit/runs/$fall"
printf 'Dieser Lauf schreibt nach %s\n' "$ergebnis"
if bash "$paket/schritt.sh" lauf --data "$arbeit" --config "$config" --scenario "$fall"; then
  printf '\nFertig. Wassertiefen: %s/depth_series\nWasserbilanz: %s/water_balance.csv\n' "$ergebnis" "$ergebnis"
else
  if [[ -f "$ergebnis/itzi.log" ]]; then
    printf 'Details zum fehlgeschlagenen Lauf: %s/itzi.log\n' "$ergebnis" >&2
  fi
  exit 1
fi
