@echo off
rem PROJECT AURORA - full ROS 2 + Gazebo simulation in WSL (after INSTALL_ROS_WSL.bat). Usage: START_ROS_SIM.bat [light^|ultra]
set PROFILE=%1
if "%PROFILE%"=="" set PROFILE=light
start "" cmd /c "timeout /t 45 >nul & start http://localhost:8080"
wsl -d AuroraROS -u root -- bash -lc "source /opt/ros/jazzy/setup.bash && source /root/aurora_ws/install/setup.bash && ros2 launch aurora_bringup aurora.launch.py profile:=%PROFILE%"
pause
