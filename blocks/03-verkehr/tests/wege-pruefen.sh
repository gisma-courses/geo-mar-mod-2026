#!/usr/bin/env bash
set -euo pipefail
verkehr_root="$(cd "$(dirname "$0")/.." && pwd)"
netlogo_dir="${1:?Pfad zur NetLogo-7-Installation angeben}"
test_dir="$(mktemp -d /tmp/wege-satelliten-test-XXXXXX)"
trap 'rm -rf "$test_dir"' EXIT
python3 "$verkehr_root/scripts/wege-bauen.py"
javac -cp "$netlogo_dir/lib/app/*" -d "$test_dir" "$verkehr_root/tests/WegeSatellitenTest.java"
java -Djava.awt.headless=true -Djava.util.prefs.userRoot="$test_dir/prefs" \
  -cp "$test_dir:$netlogo_dir/lib/app/*" WegeSatellitenTest \
  "$verkehr_root/scripts/wege-satelliten.nlogox"
