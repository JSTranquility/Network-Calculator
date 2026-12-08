@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Crea e instala el entorno virtual segun el README.md.
    exit /b 1
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed --name NetworkCalculator --collect-all customtkinter main.py
exit /b %errorlevel%