@echo off
chcp 65001 >nul
title Claude Code UI

cd /d "%~dp0"

echo.
echo   ╔══════════════════════════════════════╗
echo   ║     Claude Code UI Launcher         ║
echo   ╚══════════════════════════════════════╝
echo.
echo    [1] 浏览器模式 (Edge/Chrome --app)
echo    [2] 原生桌面窗口 (pywebview)
echo    [3] 仅启动服务器 (不打开窗口)
echo.

:: Check Python
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

:: Install dependencies
echo [*] Checking dependencies...
pip install -q fastapi uvicorn sse-starlette 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Dependency installation failed
    pause
    exit /b 1
)
echo [OK] Dependencies ready
echo.

:: Choose mode
set /p MODE="Select mode [1/2/3]: "

if "%MODE%"=="2" goto :native
if "%MODE%"=="3" goto :server_only

:: ── Browser Mode ──
echo.
echo   浏览器打开 → http://localhost:3456
echo   按 Ctrl+C 停止服务器
echo.

start "" /b cmd /c "timeout /t 2 /nobreak >nul && (start msedge --app=http://localhost:3456 --window-size=1400,900 2>nul || start chrome --app=http://localhost:3456 --window-size=1400,900 2>nul || start http://localhost:3456)"

python server.py
goto :end

:: ── Native Mode ──
:native
echo.
echo   Installing pywebview...
pip install -q pywebview 2>nul
echo.
echo   Launching native desktop window...
echo.

python native_launcher.py
goto :end

:: ── Server Only ──
:server_only
echo.
echo   Starting server at http://localhost:3456
echo   Press Ctrl+C to stop
echo.

python server.py
goto :end

:end
pause
