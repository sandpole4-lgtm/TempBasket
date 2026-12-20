@echo off
setlocal
cd /d "%~dp0"
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if not errorlevel 1 (
  python start.py %*
  goto done
)
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 (
  echo Please install Python 3.13 with pip and venv, then reopen START.cmd.
  pause
  exit /b 1
)
py -3 start.py %*
:done
if errorlevel 1 (
  echo Start failed. See README.md.
  pause
  exit /b 1
)
exit /b 0
