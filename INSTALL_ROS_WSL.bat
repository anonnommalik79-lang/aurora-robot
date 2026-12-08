@echo off
rem One-time setup: Ubuntu 24.04 in WSL (distro AuroraROS) + ROS 2 Jazzy + Gazebo Harmonic + Nav2, then builds AURORA
cd /d "%~dp0"
wsl -d AuroraROS -u root -- true >nul 2>&1
if errorlevel 1 (
  echo Installing Ubuntu 24.04 for WSL as AuroraROS ...
  wsl --install Ubuntu-24.04 --name AuroraROS --no-launch
)
for /f "delims=" %%p in ('wsl -d AuroraROS -u root -- wslpath -a "%~dp0."') do set "WSLDIR=%%p"
wsl -d AuroraROS -u root -- bash "%WSLDIR%/tools/install_ros_wsl.sh"
pause
