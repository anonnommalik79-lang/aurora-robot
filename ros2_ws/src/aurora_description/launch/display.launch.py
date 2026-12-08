"""View AURORA-01 alone in RViz with joint sliders (no simulation)."""
from launch import LaunchDescription
from launch.substitutions import Command, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg = FindPackageShare("aurora_description")
    xacro_file = PathJoinSubstitution([pkg, "urdf", "aurora.urdf.xacro"])
    description = ParameterValue(Command(["xacro ", xacro_file, " sim:=false"]), value_type=str)
    return LaunchDescription([
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[{"robot_description": description}]),
        Node(package="joint_state_publisher_gui", executable="joint_state_publisher_gui"),
        Node(package="rviz2", executable="rviz2",
             arguments=["-d", PathJoinSubstitution([pkg, "rviz", "model.rviz"])]),
    ])
