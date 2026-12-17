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
call :ensure_pip
if errorlevel 1 (
  echo Failed to repair pip in the local Python environment.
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

:ensure_pip
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if not errorlevel 1 exit /b 0
echo pip is missing or broken in the local environment. Repairing...
if exist ".venv\Lib\site-packages\pip" rmdir /s /q ".venv\Lib\site-packages\pip"
for /d %%D in (".venv\Lib\site-packages\pip-*.dist-info") do rmdir /s /q "%%~D" 2>nul
".venv\Scripts\python.exe" -m ensurepip --upgrade >nul 2>&1
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if not errorlevel 1 exit /b 0
echo Rebuilding the local Python environment...
rmdir /s /q ".venv"
%studio_python% -m venv .venv
if not exist ".venv\Scripts\python.exe" exit /b 1
".venv\Scripts\python.exe" -m ensurepip --upgrade >nul 2>&1
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if not errorlevel 1 exit /b 0
exit /b 1
