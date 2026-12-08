@echo off
rem PROJECT AURORA - 3D preview and control panel in the browser (no ROS needed)
cd /d "%~dp0"
python --version >nul 2>&1
if errorlevel 1 (
  start "AURORA server" /min powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\serve.ps1" -Port 8000
) else (
  start "AURORA server" /min python -m http.server 8000
)
timeout /t 3 >nul
start "" "http://localhost:8000/preview/"
start "" "http://localhost:8000/ros2_ws/src/aurora_dashboard/web/?demo=1"
