@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo 首次运行：创建虚拟环境并安装依赖 ...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple || goto :error
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple || goto :error
)

".venv\Scripts\pythonw.exe" main.py %*
exit /b 0

:error
echo 启动失败，请检查 Python 是否已安装（3.10+）。
pause
exit /b 1
