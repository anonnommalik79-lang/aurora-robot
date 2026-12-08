#!/bin/bash
# Installs ROS 2 Jazzy + Gazebo Harmonic + Nav2 in Ubuntu 24.04 (WSL or native, as root)
# and builds the AURORA workspace. Works from any project location.
#   sudo bash tools/install_ros_wsl.sh
set -e
export DEBIAN_FRONTEND=noninteractive
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
WS=/root/aurora_ws
echo "=== $(date) start, project: $PROJECT_DIR"
apt-get -o Acquire::Retries=10 update
apt-get -o Acquire::Retries=10 install -y software-properties-common curl ca-certificates
add-apt-repository -y universe
VER=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F tag_name | awk -F\" '{print $4}')
VER=${VER:-1.1.0}
if curl -fL --retry 10 -o /tmp/ros2-apt-source.deb \
     "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${VER}/ros2-apt-source_${VER}.noble_all.deb" \
   && dpkg -i /tmp/ros2-apt-source.deb; then
  echo "ros2-apt-source ${VER} installed"
else
  echo "falling back to the manual ROS 2 apt source"
  curl -fsSL --retry 10 https://raw.githubusercontent.com/ros/rosdistro/master/ros.key -o /usr/share/keyrings/ros-archive-keyring.gpg
  echo "deb [arch=amd64 signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] http://packages.ros.org/ros2/ubuntu noble main" \
    > /etc/apt/sources.list.d/ros2.list
fi
apt-get -o Acquire::Retries=10 update
for attempt in 1 2 3 4 5 6; do
  apt-get -o Acquire::Retries=20 install -y --fix-missing --no-install-recommends \
    ros-jazzy-ros-base ros-jazzy-rviz2 ros-jazzy-nav2-rviz-plugins ros-jazzy-navigation2 \
    ros-jazzy-ros-gz ros-jazzy-xacro ros-jazzy-robot-state-publisher ros-jazzy-joint-state-publisher-gui \
    ros-jazzy-tf2-tools python3-colcon-common-extensions python3-pil python3-numpy python3-pytest python3-yaml \
    ffmpeg procps mesa-utils && break
  echo "install attempt $attempt failed, retrying"; sleep 20; apt-get update || true
done
echo "=== $(date) packages installed"
mkdir -p "$WS" && rm -rf "$WS/src" && cp -r "$PROJECT_DIR/ros2_ws/src" "$WS/src"
cd "$WS"
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install --event-handlers console_direct+
echo "=== $(date) build done"
colcon test --packages-select aurora_core aurora_dashboard aurora_description aurora_bringup || true
colcon test-result --verbose | tee "$PROJECT_DIR/docs/colcon_test_result.txt" || true
echo "=== $(date) DONE - run START_ROS_SIM.bat"
