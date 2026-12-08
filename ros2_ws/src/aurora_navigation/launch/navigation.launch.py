"""Localization (map_server + AMCL) and Nav2 navigation servers for AURORA-01.

All Nav2 servers run as components in one container (less memory on small
machines). `profile:=light` reduces particle count and update rates.
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import ComposableNodeContainer
from launch_ros.descriptions import ComposableNode
from launch_ros.substitutions import FindPackageShare

CMD_REMAP = [("cmd_vel", "cmd_vel_nav")]


def _nodes(context):
    pkg = FindPackageShare("aurora_navigation").perform(context)
    params = LaunchConfiguration("params_file").perform(context)
    map_yaml = LaunchConfiguration("map").perform(context)
    light = LaunchConfiguration("profile").perform(context) == "light"
    bt = PathJoinSubstitution([pkg, "behavior_trees", "aurora_navigate.xml"]).perform(context)

    def comp(plugin, name, extra=None, remap=None):
        overrides = {"use_sim_time": True}
        overrides.update(extra or {})
        return ComposableNode(package=plugin.split("::")[0], plugin=plugin, name=name,
                              parameters=[params, overrides], remappings=(remap or []) + [("/tf", "tf"), ("/tf_static", "tf_static")])

    amcl_extra = {"max_particles": 700, "min_particles": 250, "max_beams": 48} if light else {}
    ctrl_extra = {"controller_frequency": 15.0} if light else {}
    container = ComposableNodeContainer(
        name="nav2_container", namespace="", package="rclcpp_components",
        executable="component_container_isolated", output="screen",
        parameters=[{"use_sim_time": True}],
        composable_node_descriptions=[
            ComposableNode(package="nav2_map_server", plugin="nav2_map_server::MapServer", name="map_server",
                           parameters=[params, {"use_sim_time": True, "yaml_filename": map_yaml}]),
            comp("nav2_amcl::AmclNode", "amcl", amcl_extra),
            comp("nav2_controller::ControllerServer", "controller_server", ctrl_extra, CMD_REMAP),
            comp("nav2_planner::PlannerServer", "planner_server"),
            comp("nav2_behaviors::BehaviorServer", "behavior_server", remap=CMD_REMAP),
            comp("nav2_bt_navigator::BtNavigator", "bt_navigator", {"default_nav_to_pose_bt_xml": bt}),
            comp("nav2_velocity_smoother::VelocitySmoother", "velocity_smoother", remap=CMD_REMAP),
            comp("nav2_lifecycle_manager::LifecycleManager", "lifecycle_manager_localization"),
            comp("nav2_lifecycle_manager::LifecycleManager", "lifecycle_manager_navigation"),
        ],
    )
    return [container]


def generate_launch_description():
    pkg = FindPackageShare("aurora_navigation")
    return LaunchDescription([
        DeclareLaunchArgument("params_file", default_value=PathJoinSubstitution([pkg, "config", "nav2_params.yaml"])),
        DeclareLaunchArgument("map", default_value=PathJoinSubstitution([pkg, "maps", "warehouse.yaml"])),
        DeclareLaunchArgument("profile", default_value="ultra"),
        OpaqueFunction(function=_nodes),
    ])
