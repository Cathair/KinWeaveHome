@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "PY=python"
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo 未找到 Python 3。请先安装 Python，并确保 python 或 py 命令可用。
    pause
    exit /b 1
  )
  set "PY=py -3"
)

%PY% -c "import paramiko" >nul 2>nul
if errorlevel 1 (
  echo 正在安装 Python SSH 依赖 paramiko...
  %PY% -m pip install --disable-pip-version-check paramiko
  if errorlevel 1 (
    echo.
    echo paramiko 安装失败。请检查网络/代理，或手动执行：
    echo   %PY% -m pip install paramiko
    pause
    exit /b 1
  )
)

set "PYTHONUTF8=1"
%PY% "%~dp0kinweave_haos_setup.py" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
  echo 脚本退出码: %RC%
)
pause
exit /b %RC%
