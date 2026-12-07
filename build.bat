@echo off
REM Builds FileOrganizer.exe (requests administrator via UAC) using PyInstaller.
REM Requires Python 3.9+ installed on Windows (python.org, tick "Add to PATH").

python -m pip install --upgrade pyinstaller || goto :err
python -m PyInstaller --noconfirm --onefile --windowed --uac-admin ^
  --name FileOrganizer file_organizer.py || goto :err

echo.
echo Done. Output: dist\FileOrganizer.exe
echo To make a setup installer, open installer.iss in Inno Setup and press Compile.
exit /b 0

:err
echo Build failed.
exit /b 1
