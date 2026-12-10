#!/bin/sh
# 纯单套对照跑批：只落 runs/single/ 单套绿灯记录，不碰合装批跑记录
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"
python3 - <<'PY'
from pathlib import Path
from harness import batch_profiles
ok = batch_profiles.run_singles()
Path("data/runs/single.log").write_text("SINGLE_PASS\n" if ok else "SINGLE_FAIL\n", encoding="utf-8")
raise SystemExit(0 if ok else 1)
PY
