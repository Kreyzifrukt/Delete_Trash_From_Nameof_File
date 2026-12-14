@echo off
setlocal
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --name UniversalRenamer main.py
if errorlevel 1 (
    echo Build failed.
    exit /b 1
)
echo.
echo Build completed. The application is in dist\UniversalRenamer\
endlocal
