#!/usr/bin/env bash
set -euo pipefail
BASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
LOG_DIR="$BASE_DIR/reports"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/masbi-$(TZ=Asia/Seoul date +%Y%m%d-%H%M%S).log"
{
    echo "=== Masbi 상품 수집 시작 ==="
    TZ=Asia/Seoul date '+%Y-%m-%d %H:%M:%S %Z'
    echo "=== 맘맘·기준픽 세 항목 수집 ==="
    "$BASE_DIR/.venv/bin/python" "$BASE_DIR/scripts/masbi_catalogue.py" --collect
    echo "=== Masbi 작업 완료 ==="
    TZ=Asia/Seoul date '+%Y-%m-%d %H:%M:%S %Z'
} 2>&1 | tee "$LOG_FILE"
