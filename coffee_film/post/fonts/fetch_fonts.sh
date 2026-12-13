#!/usr/bin/env bash
# Noto Sans SC (SIL Open Font License) for the Chinese typography.
set -euo pipefail
cd "$(dirname "$0")"
for w in Light Regular; do
  [ -f NotoSansSC-$w.otf ] || curl -fsSL -o NotoSansSC-$w.otf \
    https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/SubsetOTF/SC/NotoSansSC-$w.otf
done
ls -la *.otf
