#!/usr/bin/env bash
# Install the toolchain on a fresh cloud machine (idempotent):
# Blender 5.3.1 into /opt (+ /usr/local/bin/blender), numpy/scipy/pillow, ffmpeg check.
set -uo pipefail
if ! command -v blender >/dev/null; then
  if [ ! -x /opt/blender-5.3.1-linux-x64/blender ]; then
    echo "installing blender 5.3.1..."
    for i in 1 2 3; do
      curl -fsSL https://download.blender.org/release/Blender5.3/blender-5.3.1-linux-x64.tar.xz | tar -xJ -C /opt && break
      sleep $((5 * i))
    done
  fi
  ln -sf /opt/blender-5.3.1-linux-x64/blender /usr/local/bin/blender
fi
pip install -q numpy scipy pillow >/dev/null 2>&1 || true
command -v ffmpeg >/dev/null || echo "WARNING: ffmpeg missing (apt-get install -y ffmpeg)"
blender --version 2>/dev/null | head -1
