#!/usr/bin/env bash
# Render a frame range of one shot on a fresh cloud machine and publish it as a
# near-lossless video chunk (used to split the final render across machines).
#
#   bash coffee_film/post/remote_render.sh <shot> <start> <end> [<push-branch>]
#
# 1. installs Blender 5.3.1 (if missing) into /opt
# 2. renders frames <start>..<end> at final quality (resumable)
# 3. encodes coffee_film/output/chunks/<shot>_<start>-<end>.mkv (x264 yuv444p crf 10, ~visually lossless)
# 4. with <push-branch>: commits ONLY that chunk on a new branch of that name and pushes it
set -uo pipefail
shot="$1"; start="$2"; end="$3"; branch="${4:-}"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here"
if ! command -v blender >/dev/null; then
  if [ ! -x /opt/blender-5.3.1-linux-x64/blender ]; then
    echo "installing blender..."
    curl -fsSL https://download.blender.org/release/Blender5.3/blender-5.3.1-linux-x64.tar.xz | tar -xJ -C /opt || exit 2
  fi
  ln -sf /opt/blender-5.3.1-linux-x64/blender /usr/local/bin/blender
fi
pip install -q numpy scipy pillow >/dev/null 2>&1 || true
out="renders/$shot/final"
mkdir -p "$out/frames" output/chunks
find "$out/frames" -name '*.png' -size 0 -delete
log="$out/render_${start}_${end}.log"
echo "[$(date +%H:%M:%S)] rendering $shot $start-$end (log: coffee_film/$log)"
t0=$(date +%s)
blender -b --factory-startup --python "shots/$shot.py" -- --anim --quality final --start "$start" --end "$end" \
  > "$log" 2>&1
rc=$?
missing=0
for f in $(seq "$start" "$end"); do
  [ -s "$out/frames/$(printf %04d "$f").png" ] || missing=$((missing + 1))
done
echo "[$(date +%H:%M:%S)] blender exit $rc, $missing missing frames, $(( $(date +%s) - t0 )) s"
if [ "$missing" -ne 0 ]; then tail -n 30 "$log"; exit 3; fi
chunk="output/chunks/${shot}_$(printf %04d "$start")-$(printf %04d "$end").mkv"
ffmpeg -y -hide_banner -loglevel error -framerate 24 -start_number "$start" -i "$out/frames/%04d.png" \
  -frames:v $((end - start + 1)) -c:v libx264 -preset medium -crf 10 -pix_fmt yuv444p "$chunk" || exit 4
ls -la "$chunk"
if [ -n "$branch" ]; then
  git checkout -q -B "$branch"
  git add -f "$chunk"
  git commit -q -m "Render chunk $shot $start-$end"
  for i in 1 2 3 4; do git push -q -u origin "$branch" && break || sleep $((2 ** i)); done
  echo "pushed $chunk to $branch at $(git rev-parse HEAD)"
fi
