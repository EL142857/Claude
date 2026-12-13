#!/usr/bin/env bash
# Render shots at final quality as PNG sequences (resumable: existing frames are skipped).
#
#   post/render_final.sh s01_origin s02_roast            # whole shots
#   RANGE="1 72" post/render_final.sh s02_roast          # frame sub-range
#   QUALITY=draft NICE=0 post/render_final.sh s03_grind  # other preset / priority
#   EXTRA="--samples 24" post/render_final.sh s05_extract
#
# Output: renders/<shot>/<quality>/frames/NNNN.png, log in renders/<shot>/<quality>/render.log
set -uo pipefail
cd "$(dirname "$0")/.."
QUALITY="${QUALITY:-final}"
NICE="${NICE:-15}"
for shot in "$@"; do
  out="renders/$shot/$QUALITY"
  mkdir -p "$out/frames"
  args=(--anim --quality "$QUALITY")
  if [ -n "${RANGE:-}" ]; then
    read -r s e <<<"$RANGE"
    args+=(--start "$s" --end "$e")
  fi
  # shellcheck disable=SC2206
  args+=(${EXTRA:-})
  # drop zero-byte placeholders left by an interrupted run so they get re-rendered
  find "$out/frames" -name '*.png' -size 0 -delete
  echo "[$(date +%H:%M:%S)] $shot: start (${args[*]})" | tee -a "$out/render.log"
  t0=$(date +%s)
  nice -n "$NICE" blender -b --factory-startup --python "shots/$shot.py" -- "${args[@]}" \
    >>"$out/render.log" 2>&1
  rc=$?
  n=$(find "$out/frames" -name '*.png' -size +0 | wc -l)
  echo "[$(date +%H:%M:%S)] $shot: exit $rc, $n frames on disk, $(( $(date +%s) - t0 )) s" | tee -a "$out/render.log"
done
