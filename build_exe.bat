@echo off
rem Build both the CLI patcher and the native GUI launcher with Python 3.13.
setlocal
cd /d "%~dp0"
py -3.13 -m PyInstaller --onefile --clean --name kremiere patcher.py || exit /b 1
py -3.13 -m PyInstaller --onefile --clean --windowed --name kremiere-launcher --add-data "assets\fonts\SourceSans3-Regular.ttf.b64;assets\fonts" --add-data "assets\fonts\LICENSE.md;assets\fonts" --add-data "assets\fonts\PROVENANCE.json;assets\fonts" launcher.py || exit /b 1
echo Built: dist\kremiere.exe and dist\kremiere-launcher.exe
