"""Gazebo Harmonic warehouse + AURORA-01 spawn + ROS bridges."""
import os

from launch import LaunchDescription
from launch.actions import AppendEnvironmentVariable, DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def _setup(context):
    share = FindPackageShare("aurora_gazebo").perform(context)
    profile = LaunchConfiguration("profile").perform(context)
    gui = LaunchConfiguration("gui").perform(context) == "true"
    world = os.path.join(share, "worlds", f"warehouse_{profile}.sdf")
    x, y, yaw = (LaunchConfiguration(k).perform(context) for k in ("x", "y", "yaw"))
    gz_args = f"-r -v 2 {world}" if gui else f"-r -s -v 2 --headless-rendering {world}"
    actions = [
        AppendEnvironmentVariable("GZ_SIM_RESOURCE_PATH", os.path.join(share, "models")),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(FindPackageShare("ros_gz_sim").perform(context),
                                                       "launch", "gz_sim.launch.py")),
            launch_arguments={"gz_args": gz_args, "on_exit_shutdown": "true"}.items()),
        Node(package="ros_gz_sim", executable="create", output="screen",
             arguments=["-world", "warehouse", "-name", "aurora", "-topic", "robot_description",
                        "-x", x, "-y", y, "-z", "0.02", "-Y", yaw]),
        Node(package="ros_gz_bridge", executable="parameter_bridge", name="gz_bridge", output="screen",
             parameters=[{"config_file": os.path.join(share, "config", "bridge.yaml"), "use_sim_time": True}]),
        # lidar driver: separate process, restarted by launch if it dies
        Node(package="ros_gz_bridge", executable="parameter_bridge", name="lidar_bridge", output="screen",
             arguments=["/aurora/lidar/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan"],
             remappings=[("/aurora/lidar/scan", "/scan")],
             parameters=[{"use_sim_time": True}], respawn=True, respawn_delay=8.0),
        Node(package="ros_gz_bridge", executable="parameter_bridge", name="pose_bridge", output="screen",
             arguments=["/world/warehouse/set_pose@ros_gz_interfaces/srv/SetEntityPose"],
             parameters=[{"use_sim_time": True}]),
    ]
    if profile != "light":
        actions.append(Node(package="ros_gz_bridge", executable="parameter_bridge", name="camera_bridge",
                            output="screen", parameters=[{"config_file": os.path.join(share, "config",
                                                                                     "bridge_camera.yaml"),
                                                          "use_sim_time": True}]))
    return actions


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("profile", default_value="ultra", choices=["ultra", "light"]),
        DeclareLaunchArgument("gui", default_value="true"),
        DeclareLaunchArgument("x", default_value="-13.8"),
        DeclareLaunchArgument("y", default_value="-7.5"),
        DeclareLaunchArgument("yaw", default_value="3.14159"),
        OpaqueFunction(function=_setup),
    ])
