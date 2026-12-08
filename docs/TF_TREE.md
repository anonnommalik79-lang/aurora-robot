# Дерево координат TF

```mermaid
flowchart TD
  map -->|amcl| odom
  odom -->|Gazebo DiffDrive через ros_gz_bridge| base_footprint
  base_footprint -->|fixed, z = 0.085| base_link
  base_link -->|continuous| wheel_left_link
  base_link -->|continuous| wheel_right_link
  base_link -->|fixed| caster_front_link
  base_link -->|fixed| caster_rear_link
  base_link -->|fixed| lidar_link
  base_link -->|fixed| camera_link
  camera_link -->|fixed, оптическая ось| camera_optical_frame
  base_link -->|fixed| tof_front_link
  base_link -->|fixed, yaw = π| tof_rear_link
  base_link -->|fixed| imu_link
```

| Преобразование | Кто публикует | Частота |
|---|---|---|
| `map → odom` | `amcl` (коррекция дрейфа одометрии) | при обновлении фильтра |
| `odom → base_footprint` | плагин DiffDrive в Gazebo, мост `/model/aurora/tf → /tf` | 30 Гц |
| `base_footprint → base_link` и все датчики | `robot_state_publisher` из URDF (`/tf_static`) | static |
| `base_link → wheel_*_link` | `robot_state_publisher` по `/joint_states` из Gazebo | 50 Гц |

Почему нет конфликтов: каждое преобразование публикует ровно один узел. Gazebo публикует только `odom → base_footprint` (параметры `frame_id`/`child_frame_id` плагина DiffDrive), а не позу модели в мире; `map → odom` — только AMCL.

Позиции датчиков в `base_link` (метры):

| Фрейм | x | y | z | yaw |
|---|---|---|---|---|
| `lidar_link` | 0.270 | 0 | 0.430 | 0 |
| `camera_link` | 0.381 | 0 | 0.340 | 0 |
| `tof_front_link` | 0.392 | 0 | 0.015 | 0 |
| `tof_rear_link` | −0.392 | 0 | 0.015 | π |
| `imu_link` | 0 | 0 | 0.050 | 0 |
| `wheel_left_link` / `wheel_right_link` | 0 | ±0.215 | 0 | — |

Эти же значения использует `safety_monitor` (параметры `mounts.*` в `aurora.yaml`) для перевода точек датчиков в систему робота.

## Как проверить

```bash
ros2 run tf2_tools view_frames            # создаёт frames_<дата>.pdf
ros2 run tf2_ros tf2_echo map base_footprint
ros2 topic echo /diagnostics | grep -A3 "tf "
```

`diagnostics_manager` постоянно проверяет цепочки `map→odom`, `odom→base_footprint`, `base_link→lidar_link` и показывает их состояние в панели.
