@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
if not exist ".venv\Scripts\pythonw.exe" (
  echo Local Python environment is missing. Run the environment installer first.
  pause
  popd
  exit /b 1
)
if /i "%~1"=="--check" (
  ".venv\Scripts\python.exe" -c "from app.ui.main import MainWindow; print('Startup check OK')"
  if errorlevel 1 (
    popd
    exit /b 1
  )
  popd
  exit /b 0
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
if errorlevel 1 (
  echo Failed to start Formula Studio. Use the diagnostic launcher.
  pause
  popd
  exit /b 1
)
popd
exit /b 0
