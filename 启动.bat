@echo off
chcp 65001 >nul
cd /d "%~dp0"
start "tankbattle-server" /min python -X utf8 launch_game.py
