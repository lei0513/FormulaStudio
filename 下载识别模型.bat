@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Run the environment installer first.
  pause
  popd
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-ocr.txt -c requirements-lock.txt
if errorlevel 1 (
  pause
  popd
  exit /b 1
)
".venv\Scripts\python.exe" tools\download_models.py
if errorlevel 1 (
  pause
  popd
  exit /b 1
)
pause
popd
exit /b 0
