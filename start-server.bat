@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] 正在创建运行环境...
  python -m venv .venv || goto :err
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
)
echo [2/3] 检查依赖...
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :err
echo [3/3] 启动服务器版（默认端口 8766）...
echo 首次请用 admin / admin123 登录，并按提示修改密码。
".venv\Scripts\python.exe" app.py
goto :eof
:err
echo 启动失败，请检查是否已安装 Python 3.10 及以上版本。
pause
