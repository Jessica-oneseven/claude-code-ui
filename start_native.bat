@echo off
chcp 65001 >nul
title Claude Code UI (Native)

cd /d "%~dp0"

echo.
echo   ╔══════════════════════════════════════╗
echo   ║  Claude Code UI — Native Desktop   ║
echo   ╚══════════════════════════════════════╝
echo.

:: Check Python
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

:: Install dependencies
echo [1/2] Checking dependencies...
pip install -q fastapi uvicorn sse-starlette pywebview 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Dependency installation failed
    pause
    exit /b 1
)
echo [OK] Dependencies ready

:: Start native window
echo [2/2] Launching native desktop window...
echo.

python native_launcher.py

echo.
echo Window closed.
pause
