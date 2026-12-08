# PROJECT AURORA - ROS 2 Jazzy + Gazebo Harmonic + Nav2
FROM osrf/ros:jazzy-desktop

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      ros-jazzy-navigation2 ros-jazzy-nav2-rviz-plugins ros-jazzy-ros-gz \
      ros-jazzy-xacro ros-jazzy-robot-state-publisher ros-jazzy-joint-state-publisher-gui \
      python3-pil python3-numpy python3-pytest ffmpeg procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /aurora/ros2_ws
COPY ros2_ws/src ./src
RUN . /opt/ros/jazzy/setup.sh && colcon build --symlink-install --event-handlers console_direct-

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/entrypoint.sh"]
CMD ["ros2", "launch", "aurora_bringup", "aurora.launch.py"]
