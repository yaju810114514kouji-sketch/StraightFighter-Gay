@echo off
cd /d %~dp0
py -m pip install -r requirements.txt
py game_common_complete.py
pause
