@echo off
rem Double-click to preview the web piano. Opening index.html directly does not work:
rem browsers refuse to load the 3D model and scripts from a file:// address.
cd /d "%~dp0"
start "" "http://localhost:8000/?piece=pemberley"
python serve.py 8000
pause
