#!/usr/bin/env bash
# Usage: bash tests/pruefen.sh '/path/to/NetLogo 7.0.0'
set -euo pipefail
verkehr_root="$(cd "$(dirname "$0")/.." && pwd)"
netlogo_dir="${1:?Pfad zur NetLogo-7-Installation angeben}"
test_dir="$(mktemp -d /tmp/verkehr-stufe1-test-XXXXXX)"
trap 'rm -rf "$test_dir"' EXIT
python3 "$verkehr_root/scripts/modell-bauen.py"
javac -cp "$netlogo_dir/lib/app/*" -d "$test_dir" "$verkehr_root/tests/VerkehrStufe1Test.java"
java -Djava.awt.headless=true -Djava.util.prefs.userRoot="$test_dir/prefs" \
  -cp "$test_dir:$netlogo_dir/lib/app/*" VerkehrStufe1Test \
  "$verkehr_root/scripts/verkehr-stufe1.nlogox"
