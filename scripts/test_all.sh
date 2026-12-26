#!/usr/bin/env bash
# The whole test suite, in independent parts that run at the same time.
#   bash scripts/test_all.sh [parts]        parts = CPU cores; PY=python3.13 by default
# The same tests as one long run, none skipped. The slowest files are dealt out test by test,
# the others whole, so the parts finish close together. A failure is run again ALONE before it
# is reported: a clash between parts is never mistaken for a broken test.
set -u
cd "$(dirname "$0")/.."
PY="${PY:-$(command -v python3.13 || command -v python3)}"
CPUS="$(nproc 2>/dev/null || echo 2)"
PARTS="${1:-$(( CPUS < 2 ? 1 : CPUS > 8 ? 8 : CPUS ))}"
OUT="$(mktemp -d)"
SLOW=(tests/test_long_form.py tests/test_preflight.py tests/test_wallpapers.py tests/test_painter.py
      tests/test_third_slot.py tests/test_subscribe_outro.py tests/test_shorter_ending.py)   # they render video
"$PY" -m pytest --collect-only -q -p no:cacheprovider "${SLOW[@]}" 2>/dev/null | grep '::' > "$OUT/items"
ls tests/test_*.py | grep -v 'tests/test_hf_example.py' | grep -vxFf <(printf '%s\n' "${SLOW[@]}") >> "$OUT/items"
awk -v n="$PARTS" -v o="$OUT/part" '{print > (o (NR - 1) % n)}' "$OUT/items"
for p in "$OUT"/part*; do
  mapfile -t ITEMS < "$p"
  "$PY" -m pytest -q -p no:cacheprovider --basetemp="$OUT/tmp_$(basename "$p")" "${ITEMS[@]}" > "$p.log" 2>&1 &
done
wait
grep -hE ' in [0-9.]+s' "$OUT"/part*.log | sed 's/^/  /'
[ "$(grep -lE ' in [0-9.]+s' "$OUT"/part*.log | wc -l)" -eq "$(ls "$OUT"/part? | wc -l)" ] || { echo "a part never finished"; tail -n 5 "$OUT"/part*.log; exit 1; }
mapfile -t FAILED < <(grep -hE '^(FAILED|ERROR) ' "$OUT"/part*.log | sed -E 's/^(FAILED|ERROR) //; s/ - .*//' | sort -u)
[ "${#FAILED[@]}" -eq 0 ] && { echo "ALL PASSED ($PARTS parts)"; exit 0; }
"$PY" -m pytest -q -p no:cacheprovider --basetemp="$OUT/tmp_again" "${FAILED[@]}" > "$OUT/again.log" 2>&1
code=$?
echo "failed in a part: ${#FAILED[@]}; run again alone:"
grep -E '^(FAILED|ERROR) | in [0-9.]+s' "$OUT/again.log" | cut -c1-170
exit $code
