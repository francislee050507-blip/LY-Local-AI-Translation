@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] 创建虚拟环境 .venv ...
    python -m venv .venv || goto :error
    echo [2/3] 安装依赖 ...
    ".venv\Scripts\python.exe" -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple || goto :error
    ".venv\Scripts\python.exe" -m pip install -r requirements-build.txt -i https://pypi.tuna.tsinghua.edu.cn/simple || goto :error
)

echo [3/3] 打包 ...
".venv\Scripts\python.exe" build.py %*
if errorlevel 1 goto :error

echo.
echo 打包完成，产物在 dist\ 目录。
pause
exit /b 0

:error
echo.
echo 打包失败，请查看上面的错误信息。
pause
exit /b 1
