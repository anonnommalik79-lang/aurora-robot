"""PROJECT AURORA - the whole system with one command.

    ros2 launch aurora_bringup aurora.launch.py                 # ULTRA, Gazebo GUI, RViz, dashboard
    ros2 launch aurora_bringup aurora.launch.py profile:=light  # weak laptops
    ros2 launch aurora_bringup aurora.launch.py gui:=false rviz:=false   # headless

Arguments
  profile    ultra | light   graphics/compute profile (physics is identical)
  gui        true | false    Gazebo client window
  rviz       true | false    RViz2 engineering view
  dashboard  true | false    AURORA CONTROL web dashboard on http://localhost:8080
  battery    0..100          initial state of charge
"""
import os

from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, LogInfo, OpaqueFunction,
                            TimerAction)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def _system(context):
    share = lambda p: FindPackageShare(p).perform(context)  # noqa: E731
    profile = LaunchConfiguration("profile").perform(context)
    light = profile == "light"
    cfg = os.path.join(share("aurora_bringup"), "config", "aurora.yaml")
    stations = os.path.join(share("aurora_bringup"), "config", "stations.yaml")
    xacro = os.path.join(share("aurora_description"), "urdf", "aurora.urdf.xacro")
    description = ParameterValue(
        Command(["xacro ", xacro, f" camera:={'false' if light else 'true'}",
                 f" lidar_samples:={240 if light else 360}"]), value_type=str)
    sim_time = {"use_sim_time": True}
    battery = float(LaunchConfiguration("battery").perform(context))

    def core(executable, extra=None, params=None):
        return Node(package="aurora_core", executable=executable, name=executable, output="screen",
                    parameters=[cfg] + (params or []) + [sim_time] + ([extra] if extra else []))

    return [
        LogInfo(msg=f"PROJECT AURORA: profile={profile}"),
        Node(package="robot_state_publisher", executable="robot_state_publisher", output="screen",
             parameters=[{"robot_description": description}, sim_time]),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(share("aurora_gazebo"), "launch", "sim.launch.py")),
            launch_arguments={"profile": profile, "gui": LaunchConfiguration("gui").perform(context)}.items()),
        # robot software
        core("safety_monitor", {"lidar_stride": 2 if light else 1}),
        core("battery_manager", {"initial_percent": battery}, [stations]),
        core("telemetry_manager", {"rate": 5.0 if light else 10.0}),
        core("diagnostics_manager"),
        core("mission_manager", params=[stations]),
        Node(package="aurora_simulation", executable="world_controller", name="world_controller", output="screen",
             parameters=[cfg, sim_time]),
        # navigation starts once the simulation publishes clock and TF
        TimerAction(period=6.0, actions=[IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(share("aurora_navigation"), "launch", "navigation.launch.py")),
            launch_arguments={"profile": profile}.items())]),
        GroupAction(condition=IfCondition(LaunchConfiguration("dashboard")), actions=[
            Node(package="aurora_dashboard", executable="dashboard_bridge", name="dashboard_bridge", output="screen",
                 parameters=[cfg, stations, sim_time, {"profile": profile, "camera": not light}])]),
        GroupAction(condition=IfCondition(LaunchConfiguration("rviz")), actions=[
            Node(package="rviz2", executable="rviz2", name="rviz2", output="log",
                 arguments=["-d", os.path.join(share("aurora_description"), "rviz", "aurora_engineering.rviz")],
                 parameters=[sim_time])]),
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("profile", default_value="ultra", choices=["ultra", "light"]),
        DeclareLaunchArgument("gui", default_value="true"),
        DeclareLaunchArgument("rviz", default_value="true"),
        DeclareLaunchArgument("dashboard", default_value="true"),
        DeclareLaunchArgument("battery", default_value="100.0"),
        OpaqueFunction(function=_system),
    ])
