#!/usr/bin/env bash
# macOS / Linux 启动脚本（Windows 用户双击 start.bat）
set -e
cd "$(dirname "$0")"

PY=$(command -v python3 || command -v python)
if [ -z "$PY" ]; then
  echo "未检测到 Python 3，请先安装：https://www.python.org/downloads/"
  exit 1
fi

if [ ! -d .venv ]; then
  echo "[1/3] 创建虚拟环境 .venv ..."
  "$PY" -m venv .venv
fi
source .venv/bin/activate

echo "[2/3] 安装依赖 ..."
pip install --upgrade pip -q
pip install -r requirements.txt -q

echo "[3/3] 启动： http://127.0.0.1:8765"
export PORT=8765
( sleep 1; (command -v open >/dev/null && open http://127.0.0.1:8765) || (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:8765) || true ) &
python app.py
