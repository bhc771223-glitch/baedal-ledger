@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [1/2] Creating virtual environment...
  py -3 -m venv .venv || python -m venv .venv || goto :error
)
if not exist ".venv\installed.txt" (
  echo [2/2] Installing packages...
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
  echo ok> ".venv\installed.txt"
)
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 goto :error
exit /b 0

:error
echo.
echo Failed. Check that Python 3.11 or newer is installed (with "Add to PATH").
pause
exit /b 1
