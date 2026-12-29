#!/usr/bin/env bash
set -euo pipefail

# One-click startup script for Sealos DevBox (Linux environment)
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export INSIGHTBENCH_DATA_DIR="${INSIGHTBENCH_DATA_DIR:-$ROOT_DIR/data}"
export PORT="${PORT:-8000}"

echo "[1/3] Checking frontend static bundle..."
if [ ! -f "$ROOT_DIR/frontend/dist/index.html" ]; then
  echo "  -> Building frontend with npmmirror..."
  cd "$ROOT_DIR/frontend"
  npm config set registry https://registry.npmmirror.com
  npm install
  npm run build
fi

echo "[2/3] Checking Python dependencies..."
cd "$ROOT_DIR/backend"
if ! python3 -c "import fastapi, fitz, snownlp, docx, matplotlib" >/dev/null 2>&1; then
  pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
fi

mkdir -p "$INSIGHTBENCH_DATA_DIR/uploads" "$INSIGHTBENCH_DATA_DIR/exports"

echo "[3/3] Starting InsightBench v2.0 on 0.0.0.0:${PORT} ..."
exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
