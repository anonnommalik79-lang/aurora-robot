# PROJECT AURORA

![AURORA-01 — concept render](media/concept/01_hero_keyart.jpg)

**Автономный мобильный робот-доставщик AURORA-01 для умного склада**
ROS 2 Jazzy · Gazebo Harmonic · Nav2 · Python · Ubuntu 24.04

*Autonomous warehouse delivery robot: custom ROS 2 nodes, interfaces and safety layer on top of Nav2, a procedurally generated warehouse for Gazebo Harmonic and the AURORA CONTROL web dashboard.*

---

## Что это

AURORA-01 — дифференциальный робот (0.74 × 0.56 м, 44 кг, LiDAR 360°, камера, два ToF-датчика в бамперах, IMU), который получает заказы на доставку, сам строит маршрут по складу 30 × 20 м, объезжает препятствия, проходит через автоматические двери, возвращается на зарядку и безопасно останавливается при авариях.

Система разделена на:

| Пакет | Назначение |
|---|---|
| `aurora_interfaces` | собственные сообщения, сервисы и действие (`RobotStatus`, `DeliveryTask`, `SetDestination`, `EmergencyStop`, `Delivery.action` …) |
| `aurora_core` | узлы робота: `mission_manager`, `safety_monitor`, `battery_manager`, `telemetry_manager`, `diagnostics_manager` |
| `aurora_navigation` | конфигурация Nav2 (AMCL, NavFn, Regulated Pure Pursuit, velocity smoother), карта склада, дерево поведения |
| `aurora_description` | URDF/Xacro модели AURORA-01, меши, конфигурации RViz |
| `aurora_gazebo` | миры ULTRA и LIGHT, модели склада, погрузчика, дверей, мосты ROS ↔ Gazebo |
| `aurora_simulation` | контроллер мира (двери, погрузчик, ввод неисправностей), сценарии A–F, кинокамера |
| `aurora_dashboard` | веб-панель AURORA CONTROL и узел-мост `dashboard_bridge` |
| `aurora_bringup` | единый launch-файл и YAML-конфигурация |

**Как запустить за 1 минуту:** [START_HERE.md](START_HERE.md) (двойной клик `START_PREVIEW.bat`).

## Быстрый старт

```bash
# Ubuntu 24.04 + ROS 2 Jazzy (подробно: docs/INSTALL.md)
cd ros2_ws
rosdep install --from-paths src --ignore-src -y
colcon build --symlink-install
source install/setup.bash

ros2 launch aurora_bringup aurora.launch.py                    # ULTRA: Gazebo + RViz + панель
ros2 launch aurora_bringup aurora.launch.py profile:=light     # слабый ноутбук
ros2 launch aurora_bringup aurora.launch.py gui:=false rviz:=false   # без окон
```

Панель управления: **http://localhost:8080**

Демо-сценарии (в отдельном терминале):

```bash
ros2 run aurora_simulation scenario A     # обычная доставка
ros2 run aurora_simulation scenario all   # A–F подряд с автоматической проверкой
```

## Архитектура в одной схеме

```mermaid
flowchart LR
  subgraph GZ[Gazebo Harmonic]
    W[warehouse world] --- R[AURORA-01]
  end
  R -- /scan /aurora/tof/* /odom /tf /aurora/imu --> BR[ros_gz_bridge]
  BR --> SM[safety_monitor]
  BR --> NAV[Nav2: AMCL · planner · RPP · smoother]
  MM[mission_manager] -- navigate_to_pose --> NAV
  NAV -- /cmd_vel_smoothed --> SM -- /cmd_vel --> BR
  BM[battery_manager] -- /aurora/battery --> MM
  SM -- /aurora/safety/state --> MM
  MM -- /aurora/mission/state --> TM[telemetry_manager]
  SM --> TM
  BM --> TM
  TM -- /aurora/status --> DB[dashboard_bridge]
  DM[diagnostics_manager] -- /diagnostics --> DB
  DB <-- HTTP / SSE --> UI[AURORA CONTROL]
  WC[world_controller] -- doors / forklift --> BR
```

Подробно: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), интерфейсы: [docs/INTERFACES.md](docs/INTERFACES.md), дерево TF: [docs/TF_TREE.md](docs/TF_TREE.md).

## Соответствие заданию

| № | Требование | Где выполнено |
|---|---|---|
| 1 | ≥ 3 собственных взаимодействующих узла | 5 узлов робота + `dashboard_bridge` + `world_controller` |
| 2 | ≥ 2 механизма обмена | Topics, Services и Actions (`/aurora/delivery`) |
| 3 | собственный тип сообщения/сервиса/действия | 5 msg, 4 srv, 1 action в `aurora_interfaces` |
| 4 | конфигурация через YAML | `aurora_bringup/config/aurora.yaml`, `stations.yaml`, `nav2_params.yaml`, `bridge.yaml` |
| 5 | запуск одним launch-файлом | `ros2 launch aurora_bringup aurora.launch.py` |
| 6 | корректное дерево TF | `map → odom → base_footprint → base_link → датчики`, проверяется `diagnostics_manager` |
| 7 | нештатные ситуации → безопасное состояние | E-STOP с защёлкой, watchdog датчиков, защитные поля, низкий заряд, недостижимая цель |
| 8 | репозиторий с документацией | этот README и папка `docs/` |
| 9 | видео 1–3 мин | сценарий съёмки и инструменты записи: [docs/VIDEO.md](docs/VIDEO.md) |

Полная таблица с доказательствами: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Документация

* [Установка (Ubuntu 24.04, WSL2, Docker)](docs/INSTALL.md)
* [Руководство пользователя](docs/USER_GUIDE.md)
* [Архитектура](docs/ARCHITECTURE.md) · [Интерфейсы](docs/INTERFACES.md) · [TF](docs/TF_TREE.md)
* [Аварийные сценарии A–F](docs/SCENARIOS.md)
* [Отчёт о тестировании](docs/TEST_REPORT.md)
* [Қорғауға арналған нұсқаулық (KZ)](docs/DEFENSE_KZ.md) · [Вопросы преподавателя](docs/FAQ.md)
* [Видеодемонстрация](docs/VIDEO.md)

## Браузерное превью

`preview/` — интерактивная 3D-демонстрация склада и робота на three.js. Она использует те же меши, что и мир Gazebo, но робот там управляется упрощённой моделью на JavaScript. **Это знакомство с проектом, а не замена ROS 2:** настоящая навигация, физика и датчики работают только в симуляции.

```bash
python3 -m http.server 8000      # из корня репозитория
# открыть http://localhost:8000/preview/
```

## Концепт-арт

Иллюстрации ниже — концепт-рендеры дизайна (key art). Это **не** кадры симуляции; реальные скриншоты Gazebo, RViz и панели находятся в `media/screenshots/`.

| | | |
|---|---|---|
| ![](media/concept/02_robot_front34.jpg) | ![](media/concept/03_robot_side.jpg) | ![](media/concept/04_robot_rear34.jpg) |
| ![](media/concept/07_charging_dock.jpg) | ![](media/concept/08_obstacle_scene.jpg) | ![](media/concept/06_warehouse_aerial.jpg) |
| ![](media/concept/05_robot_cargo.jpg) | ![](media/concept/09_estop_scene.jpg) | ![](media/concept/12_video_outro_bg.jpg) |

Вся галерея: [docs/GALLERY.md](docs/GALLERY.md)

## Генерация мира

Склад, карта Nav2, координаты станций и меши строятся одним генератором из `tools/worldgen/layout.py`:

```bash
python3 -m tools.worldgen.build
```

Поэтому стены и стеллажи в Gazebo, препятствия на карте AMCL/Nav2 и станции в `stations.yaml` всегда совпадают (это проверяет тест `aurora_bringup/test/test_config.py`).

## Лицензия

Apache-2.0. Используемые сторонние компоненты: three.js (MIT) в `preview/vendor`.
