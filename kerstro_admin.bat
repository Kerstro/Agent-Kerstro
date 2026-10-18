@echo off
setlocal
set "KERSTRO_PYTHON=%~dp0.venv\Scripts\python.exe"
set "KERSTRO_ROOT=%~dp0"
if not exist "%KERSTRO_PYTHON%" (
  echo Kerstro virtual environment not found. Create .venv and install requirements.txt first.
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath $env:KERSTRO_PYTHON -ArgumentList '-m voice_main' -WorkingDirectory $env:KERSTRO_ROOT -Verb RunAs"
endlocal
