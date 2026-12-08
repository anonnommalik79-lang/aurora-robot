cmake_minimum_required(VERSION 3.8)
project(aurora_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(std_msgs REQUIRED)
find_package(geometry_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/DeliveryTask.msg"
  "msg/MissionEvent.msg"
  "msg/MissionState.msg"
  "msg/RobotStatus.msg"
  "msg/SafetyState.msg"
  "srv/EmergencyStop.srv"
  "srv/InjectFault.srv"
  "srv/MissionCommand.srv"
  "srv/SetDestination.srv"
  "action/Delivery.action"
  DEPENDENCIES builtin_interfaces std_msgs geometry_msgs
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
