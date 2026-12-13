#!/usr/bin/env bash
# Render a frame range of one shot on a fresh cloud machine and publish it as a
# near-lossless video chunk (for splitting the final render across machines).
#
#   bash coffee_film/post/remote_render.sh <shot> <start> <end> [--push]
#
# 1. installs Blender 5.3.1 (if missing) into /opt
# 2. renders frames <start>..<end> at final quality
# 3. encodes coffee_film/output/chunks/<shot>_<start>-<end>.mkv (x264 yuv444p crf 6)
# 4. with --push: commits only that chunk and pushes the current branch
set -euo pipefail
shot="$1"; start="$2"; end="$3"; push="${4:-}"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here"
if ! command -v blender >/dev/null; then
  if [ ! -x /opt/blender-5.3.1-linux-x64/blender ]; then
    curl -fsSL https://download.blender.org/release/Blender5.3/blender-5.3.1-linux-x64.tar.xz | tar -xJ -C /opt
  fi
  ln -sf /opt/blender-5.3.1-linux-x64/blender /usr/local/bin/blender
fi
[ -f post/fonts/NotoSansSC-Light.otf ] || bash post/fonts/fetch_fonts.sh || true
out="renders/$shot/final"
mkdir -p "$out/frames" output/chunks
blender -b --factory-startup --python "shots/$shot.py" -- --anim --quality final --start "$start" --end "$end" \
  > "$out/render_${start}_${end}.log" 2>&1
n=$(find "$out/frames" -name '*.png' -size +0 | wc -l)
echo "rendered $n frames"
chunk="output/chunks/${shot}_$(printf %04d "$start")-$(printf %04d "$end").mkv"
ffmpeg -y -hide_banner -loglevel error -framerate 24 -start_number "$start" -i "$out/frames/%04d.png" \
  -frames:v $((end - start + 1)) -c:v libx264 -preset slow -crf 6 -pix_fmt yuv444p "$chunk"
ls -la "$chunk"
if [ "$push" = "--push" ]; then
  git add -f "$chunk"
  git commit -m "Render chunk $shot $start-$end"
  git push -u origin HEAD
fi
