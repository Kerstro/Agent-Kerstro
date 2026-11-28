@echo off
setlocal
for %%I in ("%~dp0..") do set "KERSTRO_ROOT=%%~fI"
set "KERSTRO_PYTHON=%KERSTRO_ROOT%\.venv\Scripts\python.exe"
if not exist "%KERSTRO_PYTHON%" (
  echo Kerstro virtual environment not found. Create .venv and install requirements.txt first.
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath $env:KERSTRO_PYTHON -ArgumentList '-m voice_main' -WorkingDirectory $env:KERSTRO_ROOT -Verb RunAs"
endlocal
