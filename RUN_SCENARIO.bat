@echo off
rem Runs the six demo scenarios A-F against the running simulation
wsl -d AuroraROS -u root -- bash -lc "source /opt/ros/jazzy/setup.bash && source /root/aurora_ws/install/setup.bash && ros2 run aurora_simulation scenario %1"
pause
