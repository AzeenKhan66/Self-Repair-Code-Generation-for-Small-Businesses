@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
if exist "runtime\python.exe" (
  "runtime\python.exe" -m scripts.launch
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m scripts.launch
) else (
  echo The portable Python runtime is missing. Extract the full Windows ZIP first.
  pause
  exit /b 1
)
if errorlevel 1 (
  echo SRDS could not start. Check the message above.
  pause
  exit /b 1
)
