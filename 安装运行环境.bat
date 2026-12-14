@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
set "studio_python=python"
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if errorlevel 1 (
  py -3.12 -c "import sys" >nul 2>&1
  if not errorlevel 1 set "studio_python=py -3.12"
)
%studio_python% -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.12 and enable Add Python to PATH first.
  pause
  popd
  exit /b 1
)
if /i "%~1"=="--check" (
  echo Python 3.12 check OK
  popd
  exit /b 0
)
if not exist ".venv\Scripts\python.exe" %studio_python% -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo Failed to create the Python environment.
  pause
  popd
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt -c requirements-lock.txt
if errorlevel 1 (
  pause
  popd
  exit /b 1
)
echo Base environment installed. Use the model installer to enable OCR.
pause
popd
exit /b 0
