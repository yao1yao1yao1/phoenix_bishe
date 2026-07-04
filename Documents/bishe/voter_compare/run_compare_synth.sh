#!/usr/bin/env bash
set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
COMPARE_DIR="$ROOT_DIR/Documents/bishe/voter_compare"
FULL_DIR="$COMPARE_DIR/raw_logs/full"
SEG_DIR="$COMPARE_DIR/raw_logs/segmented"
COMMON_DIR="$COMPARE_DIR/raw_logs/common"
UPSTREAM_DIR="$ROOT_DIR/Documents/bishe/voter_synth_compare"
UPSTREAM_RAW="$UPSTREAM_DIR/voter_synth_raw"

mkdir -p "$FULL_DIR" "$SEG_DIR" "$COMMON_DIR"

set +e
bash "$UPSTREAM_DIR/run_voter_synth_compare.sh" > "$COMMON_DIR/synth_run.log" 2>&1
RC=$?
set -e
printf '%s\n' "$RC" > "$COMMON_DIR/synth_run.log.exitcode"
printf '\nEXIT_CODE=%s\n' "$RC" >> "$COMMON_DIR/synth_run.log"

cp "$UPSTREAM_RAW/full_32bit_voter_stat.txt" "$FULL_DIR/synth_stat.txt"
cp "$UPSTREAM_RAW/full_32bit_voter_timing.txt" "$FULL_DIR/synth_timing.txt"
cp "$UPSTREAM_RAW/full_32bit_voter_activity.log" "$FULL_DIR/synth_activity.log"
cp "$UPSTREAM_RAW/segmented_error_tolerant_voter_stat.txt" "$SEG_DIR/synth_stat.txt"
cp "$UPSTREAM_RAW/segmented_error_tolerant_voter_timing.txt" "$SEG_DIR/synth_timing.txt"
cp "$UPSTREAM_RAW/segmented_error_tolerant_voter_activity.log" "$SEG_DIR/synth_activity.log"
cp "$UPSTREAM_RAW/environment.txt" "$COMMON_DIR/synth_environment.txt"
cp "$UPSTREAM_DIR/voter_synth_summary.md" "$COMMON_DIR/upstream_voter_synth_summary.md"

if [ "$RC" -eq 0 ]; then
    echo "[PASS] synthesis comparison"
else
    echo "[FAIL] synthesis comparison (exit=$RC)"
fi

echo "Synthesis logs copied into $COMPARE_DIR/raw_logs"
exit 0
