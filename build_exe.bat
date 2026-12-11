@echo off
rem Build a standalone kremiere.exe (no Python needed on target machines).
rem Requires: pip install pyinstaller   (build machine only)
setlocal
cd /d "%~dp0"
python -m PyInstaller --onefile --clean --name kremiere patcher.py || (
  echo PyInstaller not available. Run: python -m pip install pyinstaller
  exit /b 1
)
echo.
echo Built: dist\kremiere.exe
echo Usage: dist\kremiere.exe detect ^| backup ^| apply ^| verify ^| rollback
