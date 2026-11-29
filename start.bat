@echo off
chcp 65001 >nul
title 教育督导中心信息员评教分析平台
cd /d "%~dp0"

echo ============================================
echo   教育督导中心信息员评教分析平台  启动中
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未检测到 Python。请先安装 Python 3.10 或更高版本：
  echo        https://www.python.org/downloads/
  echo        安装时务必勾选 "Add Python to PATH"。
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] 首次运行，正在创建运行环境 .venv ...
  python -m venv .venv
  if errorlevel 1 (
    echo [错误] 创建虚拟环境失败。请检查 Python 安装是否完整。
    pause
    exit /b 1
  )
)

echo [2/3] 检查依赖 ...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
if errorlevel 1 (
  echo [错误] 依赖安装失败。若网络受限，可改用国内镜像：
  echo        pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
  pause
  exit /b 1
)

echo [3/3] 启动服务，浏览器将自动打开 ...
set PORT=8765
start "" "http://127.0.0.1:8765"
echo.
echo   访问地址： http://127.0.0.1:8765
echo   关闭本窗口即停止服务。
echo.
".venv\Scripts\python.exe" app.py

pause
