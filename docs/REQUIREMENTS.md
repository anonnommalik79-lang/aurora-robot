# Соответствие требованиям задания (тема №1 — мобильный робот-доставщик)

| № | Требование | Как выполнено | Как показать на защите |
|---|---|---|---|
| 1 | Минимум три самостоятельно разработанных взаимодействующих ROS-узла | `mission_manager`, `safety_monitor`, `battery_manager`, `telemetry_manager`, `diagnostics_manager` (пакет `aurora_core`), `dashboard_bridge`, `world_controller` — 7 собственных узлов на Python | `ros2 node list`, `rqt_graph`, панель → «Узлы ROS 2» |
| 2 | Минимум два механизма обмена (Topics / Services / Actions) | все три: топики (`/aurora/status`, `/aurora/safety/state`…), сервисы (`/aurora/set_destination`, `/aurora/safety/emergency_stop`, `/aurora/mission/command`), действие `/aurora/delivery` с обратной связью; плюс клиенты действий Nav2 | `ros2 topic list`, `ros2 service list`, `ros2 action list`, `ros2 action send_goal --feedback …` |
| 3 | Минимум один собственный тип сообщения, сервиса или действия | 5 сообщений, 4 сервиса, 1 действие в пакете `aurora_interfaces` | `ros2 interface show aurora_interfaces/action/Delivery` |
| 4 | Конфигурирование через YAML | `aurora_bringup/config/aurora.yaml` (параметры всех узлов), `stations.yaml` (станции), `aurora_navigation/config/nav2_params.yaml`, `aurora_gazebo/config/bridge.yaml` | изменить `fields.slow_distance` или `battery.low` и перезапустить |
| 5 | Запуск всей системы одним Launch-файлом | `ros2 launch aurora_bringup aurora.launch.py [profile:=light]` поднимает Gazebo, мосты, Nav2, узлы робота, панель и RViz | одна команда |
| 6 | Корректное дерево координат TF без разрывов и конфликтов | `map → odom → base_footprint → base_link → датчики`; каждое преобразование публикует один источник; `diagnostics_manager` проверяет цепочку | `ros2 run tf2_tools view_frames`, [TF_TREE.md](TF_TREE.md) |
| 7 | Обработка нештатных ситуаций с переходом в безопасное состояние | E-STOP с защёлкой и защищённым сбросом; watchdog датчиков (SENSOR_FAULT → SAFE_STOP); защитное/предупреждающее поля; низкий заряд → возврат на зарядку; недостижимая цель → отказ без движения; после любой аварии — блокировка до RESUME | сценарии D, E, B, C, F ([SCENARIOS.md](SCENARIOS.md)) |
| 8 | Репозиторий с документацией, инструкциями сборки и запуска, реальной историей изменений участников | README, `docs/` (архитектура, интерфейсы, TF, установка, руководство, сценарии, тесты, защита), история Git ведётся участниками проекта | `git log --stat` |
| 9 | Видеодемонстрация 1–3 минуты | инструменты записи реальной симуляции и раскадровка с казахскими субтитрами: [VIDEO.md](VIDEO.md) | файл `media/video/aurora_demo.mp4` |

## Дополнительно (сверх задания)

* Собственная модель робота AURORA-01 в URDF/Xacro с массами, инерциями и коллизиями; датчики Gazebo (gpu_lidar, 2 ToF, IMU, камера) согласованы с визуальной моделью.
* Процедурно сгенерированный склад: стеллажи с грузами, автоматические двери, док-станция, погрузчик, клетка опасных грузов, разметка и вывески на трёх языках.
* Энергетическая модель батареи по реальному движению.
* Веб-панель AURORA CONTROL на казахском, русском и английском.
* Профили ULTRA / LIGHT.
* Автоматические сценарии-тесты A–F, модульные тесты логики.
* Интерактивное 3D-превью в браузере.
