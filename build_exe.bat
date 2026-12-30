@echo off
setlocal
cd /d "%~dp0"
title StraightFighter - Build EXE

echo ============================================
echo  StraightFighter EXE builder
echo ============================================
echo.

rem --- Check Python launcher ---
where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python launcher "py" was not found.
  echo Install Python from https://www.python.org/
  echo and check "Add python.exe to PATH" during install.
  echo.
  pause
  exit /b 1
)

rem --- Check required files and folders ---
if not exist "game_common_complete.py" goto missing
if not exist "characters" goto missing
if not exist "stages" goto missing
if not exist "fonts" goto missing
goto files_ok
:missing
echo [ERROR] Required files/folders were not found.
echo Put build_exe.bat in the extracted StraightFighter folder,
echo next to game_common_complete.py, characters, stages and fonts.
echo Do not run it inside the zip file. Extract the zip first.
echo.
pause
exit /b 1
:files_ok

echo [1/3] Installing pygame-ce and PyInstaller...
py -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
  echo.
  echo [ERROR] Install failed. Check your internet connection and try again.
  pause
  exit /b 1
)

echo.
echo [2/3] Building StraightFighter.exe ...
echo This can take a few minutes. Please wait.
py -m PyInstaller --noconfirm --clean --onefile --windowed --name StraightFighter --add-data "characters;characters" --add-data "stages;stages" --add-data "fonts;fonts" game_common_complete.py
if errorlevel 1 (
  echo.
  echo [ERROR] Build failed.
  echo Try deleting the "build" and "dist" folders and
  echo "StraightFighter.spec", then run build_exe.bat again.
  pause
  exit /b 1
)

echo.
echo [3/3] Done!
echo Your game is here:
echo   dist\StraightFighter.exe
echo.
echo Double-click it to test. To give it to a friend,
echo send only that one exe file. Python is not needed
echo on your friend's PC.
echo.
explorer "%~dp0dist"
pause
endlocal
