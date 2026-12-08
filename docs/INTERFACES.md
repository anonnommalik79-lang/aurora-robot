# Интерфейсы

## Topics

| Топик | Тип | Издатель | Подписчики |
|---|---|---|---|
| `/scan` | sensor_msgs/LaserScan | lidar_bridge (Gazebo gpu_lidar, 360°, 10 Гц) | safety_monitor, amcl, costmaps, dashboard_bridge |
| `/aurora/tof/front`, `/aurora/tof/rear` | sensor_msgs/LaserScan | gz_bridge (ToF в бамперах, 15 Гц) | safety_monitor, local_costmap |
| `/aurora/imu` | sensor_msgs/Imu | gz_bridge | diagnostics_manager |
| `/odom` | nav_msgs/Odometry | gz_bridge (DiffDrive) | Nav2, safety_monitor, battery_manager, telemetry_manager |
| `/tf`, `/tf_static` | tf2_msgs/TFMessage | gz_bridge, robot_state_publisher, amcl | все |
| `/joint_states` | sensor_msgs/JointState | gz_bridge | robot_state_publisher |
| `/cmd_vel_nav` | geometry_msgs/Twist | controller_server, behavior_server | velocity_smoother |
| `/cmd_vel_smoothed` | geometry_msgs/Twist | velocity_smoother | safety_monitor |
| `/cmd_vel` | geometry_msgs/Twist | **safety_monitor** | gz_bridge → DiffDrive |
| `/aurora/safety/state` | aurora_interfaces/SafetyState | safety_monitor | mission_manager, telemetry_manager, dashboard_bridge |
| `/aurora/battery` | sensor_msgs/BatteryState | battery_manager | mission_manager, telemetry_manager, dashboard_bridge |
| `/aurora/mission/state` | aurora_interfaces/MissionState | mission_manager | telemetry_manager, dashboard_bridge |
| `/aurora/status` | aurora_interfaces/RobotStatus | telemetry_manager | dashboard_bridge, scenario |
| `/aurora/trail` | nav_msgs/Path | telemetry_manager | RViz, dashboard_bridge |
| `/aurora/events` | aurora_interfaces/MissionEvent | все узлы робота | dashboard_bridge, scenario |
| `/aurora/markers` | visualization_msgs/MarkerArray | mission_manager | RViz |
| `/diagnostics` | diagnostic_msgs/DiagnosticArray | diagnostics_manager | dashboard_bridge, rqt_robot_monitor |
| `/plan` | nav_msgs/Path | planner_server | world_controller, dashboard_bridge, RViz |
| `/aurora/door_d1/cmd`, `/aurora/door_d2/cmd` | std_msgs/Float64 | world_controller | gz_bridge → JointPositionController |
| `/model/forklift/cmd_vel` | geometry_msgs/Twist | world_controller | gz_bridge |
| `/aurora/sim/state` | std_msgs/String (JSON) | world_controller | dashboard_bridge |
| `/aurora/camera/image` | sensor_msgs/Image | camera_bridge (ULTRA) | dashboard_bridge (MJPEG), RViz |

## Services

| Сервис | Тип | Сервер | Назначение |
|---|---|---|---|
| `/aurora/set_destination` | aurora_interfaces/SetDestination | mission_manager | отправить робота к станции или в точку |
| `/aurora/mission/command` | aurora_interfaces/MissionCommand | mission_manager | PAUSE, RESUME, RETURN_HOME, CANCEL, CLEAR_QUEUE |
| `/aurora/safety/emergency_stop` | aurora_interfaces/EmergencyStop | safety_monitor | включить / безопасно сбросить E-STOP |
| `/aurora/sim/inject_fault` | aurora_interfaces/InjectFault | world_controller | препятствие, отказ лидара, ускоренный разряд, погрузчик |
| `/world/warehouse/set_pose` | ros_gz_interfaces/SetEntityPose | pose_bridge | перемещение тележки-препятствия |
| `/battery_manager/set_parameters` | rcl_interfaces/SetParameters | battery_manager | изменение `drain_multiplier` во время работы |

## Actions

| Действие | Тип | Сервер | Клиенты |
|---|---|---|---|
| `/aurora/delivery` | aurora_interfaces/Delivery | mission_manager | dashboard_bridge, scenario, `ros2 action send_goal` |
| `navigate_to_pose` | nav2_msgs/NavigateToPose | bt_navigator | mission_manager |
| `compute_path_to_pose` | nav2_msgs/ComputePathToPose | planner_server | mission_manager (проверка достижимости) |

## Собственные типы (`aurora_interfaces`)

### msg/RobotStatus.msg
Сводная телеметрия 10 Гц: поза в `map` (x, y, yaw), признак локализации и ошибка AMCL, измеренные и командные скорости, одометр, батарея (%, В, А, Вт, зарядка), режим и прогресс миссии, счётчики доставок, уровень безопасности, лимит скорости, расстояние до ближайшего препятствия.

### msg/SafetyState.msg
Уровни `OK / WARNING / PROTECTIVE_STOP / SENSOR_FAULT / EMERGENCY_STOP`, причина, текущий лимит скорости, расстояние и пеленг до препятствия, состояние защёлки E-STOP, исправность лидара, ToF и одометрии, «возраст» последнего скана.

### msg/MissionState.msg
Режим (`IDLE, NAVIGATING, PAUSED, RETURNING, CHARGING, EMERGENCY_STOP, SAFE_STOP, ERROR`), текущая задача (`DeliveryTask`), целевая станция, прогресс, оставшаяся дистанция, ETA, счётчики, длина очереди, число восстановлений Nav2, текстовое сообщение.

### msg/DeliveryTask.msg
`task_id`, список станций `stops[]`, `return_home`, приоритет, состояние (`QUEUED … CANCELED`), индекс текущей точки, время создания, источник.

### msg/MissionEvent.msg
Запись журнала: время, уровень (`INFO/WARN/ERROR`), узел-источник, стабильный код (`TASK_ACCEPTED`, `UNREACHABLE`, `ESTOP_ENGAGED`…), текст.

### srv/SetDestination.srv
```
string station
bool use_pose
float64 x
float64 y
float64 yaw
---
bool accepted
string task_id
string message
```

### srv/EmergencyStop.srv
```
bool engage        # true — защёлкнуть, false — запросить сброс
string source
string reason
---
bool success
bool latched
string message
```

### srv/MissionCommand.srv
`PAUSE=0, RESUME=1, RETURN_HOME=2, CANCEL=3, CLEAR_QUEUE=4` → `success, message`.

### srv/InjectFault.srv
`fault` (`obstacle`, `lidar_dropout`, `battery_drain`, `forklift`), `active`, `value` → `success, message`. Только для испытаний в симуляции.

### action/Delivery.action
```
# goal
string task_id
string[] stops
bool return_home
uint8 priority
---
# result
bool success
uint8 completed_stops
float32 distance_travelled
float32 duration
string error_code
string message
---
# feedback
string state
uint8 stop_index
uint8 total_stops
string current_stop
float32 distance_remaining
float32 progress
float32 eta
uint8 recoveries
```

## Примеры из командной строки

```bash
ros2 service call /aurora/set_destination aurora_interfaces/srv/SetDestination "{station: DISPATCH_2}"
ros2 action send_goal --feedback /aurora/delivery aurora_interfaces/action/Delivery "{stops: [RACK_A, DISPATCH_2], return_home: true}"
ros2 service call /aurora/safety/emergency_stop aurora_interfaces/srv/EmergencyStop "{engage: true, source: cli, reason: test}"
ros2 service call /aurora/safety/emergency_stop aurora_interfaces/srv/EmergencyStop "{engage: false, source: cli}"
ros2 service call /aurora/mission/command aurora_interfaces/srv/MissionCommand "{command: 1}"   # RESUME
ros2 topic echo /aurora/status --once
```
