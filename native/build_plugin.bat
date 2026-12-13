@echo off
setlocal
rem Build assets\native\kremiere.dll - Qt style plugin for Kdenlive on Windows.
rem
rem ABI NOTE (verified 2026-12-13): Kdenlive's bundled Qt 6.12.0 is a MinGW
rem (Itanium-mangled) build - its Qt6Core.dll exports _ZN7QObject... symbols
rem and ships libstdc++-6.dll/libgcc_s_seh-1.dll. An MSVC-built plugin fails
rem to load there (STATUS_ENTRYPOINT_NOT_FOUND, 94 missing MSVC-mangled
rem imports). This script therefore builds with MinGW g++ (static libstdc++,
rem no versioned GLIBCXX dependency) and links Kdenlive's own Qt dlls; only
rem the Qt 6.12.0 headers/moc come from QT_DIR. The launcher additionally
rem gates installs on the target Qt reporting version 6.12.0 and carrying
rem Itanium-mangled exports, so an incompatible Qt is skipped, never patched.
rem
rem Requirements: MinGW g++ on PATH (or GPP), VS not needed. QT_DIR points at
rem a Qt 6.12.0 tree for headers/moc/bin only. KDENLIVE_BIN points at the
rem target Kdenlive bin dir whose Qt dlls are linked.
if "%QT_DIR%"=="" set QT_DIR=C:\Users\rafael\Qt612\6.12.0\msvc2022_64
if "%KDENLIVE_BIN%"=="" set KDENLIVE_BIN=C:\Program Files\Kdenlive\bin
if "%GPP%"=="" set GPP=g++
cd /d "%~dp0.."
mkdir build\native assets\native 2>nul
"%QT_DIR%\bin\moc.exe" -I"%QT_DIR%\include" -I"%QT_DIR%\include\QtCore" -I"%QT_DIR%\include\QtGui" -I"%QT_DIR%\include\QtWidgets" native\kremiere_style.cpp -o build\native\moc_kremiere_style.cpp
if errorlevel 1 exit /b 1
"%GPP%" -std=c++17 -O2 -DNDEBUG -DQT_NO_DEBUG -DQT_PLUGIN -DQT_CORE_LIB -DQT_GUI_LIB -DQT_WIDGETS_LIB -I"%QT_DIR%\include" -I"%QT_DIR%\include\QtCore" -I"%QT_DIR%\include\QtGui" -I"%QT_DIR%\include\QtWidgets" -I native -I build\native -shared native\kremiere_style.cpp -o assets\native\kremiere.dll "%KDENLIVE_BIN%\Qt6Core.dll" "%KDENLIVE_BIN%\Qt6Gui.dll" "%KDENLIVE_BIN%\Qt6Widgets.dll" -static-libgcc -static-libstdc++
if errorlevel 1 exit /b 1
echo Built assets\native\kremiere.dll
