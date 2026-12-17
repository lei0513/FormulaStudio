@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Local Python environment is missing.
  pause
  popd
  exit /b 1
)
".venv\Scripts\python.exe" main.py
set "studio_exit=%errorlevel%"
echo Formula Studio exit code: %studio_exit%
pause
popd
exit /b %studio_exit%
