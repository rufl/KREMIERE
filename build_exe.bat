@echo off
setlocal
cd /d "%~dp0"
py -3.13 tools/build_release.py
exit /b %errorlevel%
