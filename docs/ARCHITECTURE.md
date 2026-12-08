# Архитектура PROJECT AURORA

![склад](../media/concept/06_warehouse_aerial.jpg)

## 1. Принципы

1. **Один источник истины для геометрии.** Склад описан один раз в `tools/worldgen/layout.py`; из него генерируются мир Gazebo, карта Nav2, координаты станций и сцена браузерного превью.
2. **Навигация — стандартный стек Nav2, логика робота — свои узлы.** Мы не переписываем планировщик и локализацию, а строим поверх них систему заданий, безопасности, энергетики и телеметрии.
3. **Безопасность — последний элемент цепочки скоростей.** Ни одна команда не попадает на колёса, минуя `safety_monitor`.
4. **Реальные данные.** Всё, что показывает панель, приходит из топиков работающей системы.

## 2. Узлы

| Узел | Пакет | Роль | Частота |
|---|---|---|---|
| `mission_manager` | aurora_core | очередь заказов, сервер действия `Delivery`, клиент Nav2, политика заряда, реакция на аварии | 5 Гц |
| `safety_monitor` | aurora_core | защитное и предупреждающее поля, watchdog датчиков, защёлка E-STOP, финальный ограничитель скорости | 20 Гц |
| `battery_manager` | aurora_core | модель 13S Li-ion батареи по реальному движению, зарядка на док-станции | 10 Гц шаг / 2 Гц публикация |
| `telemetry_manager` | aurora_core | объединение TF, одометрии, батареи, миссии и безопасности в `RobotStatus`, пройденный путь | 10 Гц |
| `diagnostics_manager` | aurora_core | живость узлов, частоты топиков, свежесть TF, загрузка CPU/RAM, real-time factor | 1 Гц |
| `dashboard_bridge` | aurora_dashboard | HTTP-сервер панели, Server-Sent Events, команды → сервисы и действия | по событиям |
| `world_controller` | aurora_simulation | автоматические двери, погрузчик, ввод неисправностей (только в симуляции) | 10 Гц |
| Nav2 | navigation2 | `map_server`, `amcl`, `planner_server` (NavFn A*), `controller_server` (Regulated Pure Pursuit), `behavior_server`, `bt_navigator`, `velocity_smoother` — в одном контейнере компонентов | — |

Почему узлов именно столько: каждый отвечает за отдельный отказоустойчивый контур. Например, если упадёт `dashboard_bridge`, робот продолжит работу; если упадёт `safety_monitor`, робот остановится, потому что `mission_manager` не начинает движение без живого монитора безопасности (`require_safety_monitor: true`), а на колёса перестанут идти команды.

## 3. Граф взаимодействия

```mermaid
flowchart TB
  subgraph SIM[Gazebo Harmonic · мир warehouse]
    ROBOT[AURORA-01<br/>DiffDrive · gpu_lidar · ToF×2 · IMU · camera]
    DOORS[двери D1/D2<br/>JointPositionController]
    FORK[погрузчик<br/>DiffDrive]
  end
  ROBOT -->|/scan · lidar_bridge| SM
  ROBOT -->|/aurora/tof/front, rear| SM
  ROBOT -->|/odom /tf /joint_states /aurora/imu| NAV
  SM[safety_monitor] -->|/cmd_vel| ROBOT
  NAV[Nav2] -->|/cmd_vel_smoothed| SM
  MM[mission_manager] -->|action navigate_to_pose<br/>action compute_path_to_pose| NAV
  SM -->|/aurora/safety/state| MM
  BM[battery_manager] -->|/aurora/battery| MM
  MM -->|/aurora/mission/state| TM[telemetry_manager]
  SM --> TM
  BM --> TM
  TM -->|/aurora/status /aurora/trail| DB[dashboard_bridge]
  DG[diagnostics_manager] -->|/diagnostics| DB
  ALL((все узлы)) -->|/aurora/events| DB
  DB -->|srv set_destination · mission/command<br/>action /aurora/delivery| MM
  DB -->|srv emergency_stop| SM
  DB -->|srv inject_fault| WC[world_controller]
  WC -->|/aurora/door_*/cmd · forklift cmd_vel| DOORS & FORK
```

## 4. Цепочка скоростей

```
controller_server ─┐
behavior_server ───┴─ /cmd_vel_nav ─► velocity_smoother ─ /cmd_vel_smoothed ─► safety_monitor ─ /cmd_vel ─► ros_gz_bridge ─► DiffDrive
```

* `velocity_smoother` ограничивает ускорение (0.5 м/с²) и торможение (0.9 м/с²) — плавный разгон и остановка.
* `safety_monitor` проецирует коридор шириной с робота вперёд (или назад) и считает свободную дистанцию по точкам лидара и ToF-датчиков:
  * `< 0.28 м` — **PROTECTIVE_STOP**, движение в эту сторону запрещено (отпускание после 0.40 м, гистерезис);
  * `< 1.2 м` — **WARNING**, скорость линейно уменьшается до 25 %;
  * нет данных от лидара/ToF/одометрии дольше таймаута — **SENSOR_FAULT**, скорость 0;
  * защёлка **EMERGENCY_STOP** — скорость 0 до безопасного сброса (сброс разрешён только когда робот стоит и датчики исправны).

## 5. Конечный автомат миссии

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> NAVIGATING: задание в очереди и заряд ≥ 30 %
  NAVIGATING --> NAVIGATING: остановка (погрузка 3 с) → следующая точка
  NAVIGATING --> IDLE: задание выполнено / UNREACHABLE / NAV_FAILED
  NAVIGATING --> RETURNING: return_home или заряд < 20 %
  RETURNING --> CHARGING: прибыл на док и заряд < 80 %
  RETURNING --> IDLE: прибыл на док, заряд достаточен
  CHARGING --> IDLE: заряд ≥ 80 %
  NAVIGATING --> PAUSED: оператор PAUSE
  RETURNING --> PAUSED: оператор PAUSE
  PAUSED --> NAVIGATING: RESUME
  NAVIGATING --> EMERGENCY_STOP: E-STOP
  RETURNING --> EMERGENCY_STOP: E-STOP
  NAVIGATING --> SAFE_STOP: SENSOR_FAULT
  EMERGENCY_STOP --> PAUSED: безопасный сброс
  SAFE_STOP --> PAUSED: датчик восстановлен
```

Ключевое правило: после любой аварии робот **не уезжает сам**. Он переходит в `PAUSED`, и движение разрешается только командой оператора `RESUME`.

## 6. Обработка заданий

1. Заказ приходит через действие `/aurora/delivery` (список станций) или сервис `/aurora/set_destination` (одна точка).
2. `mission_manager` проверяет станции, ставит задачу в приоритетную очередь (`TaskQueue`).
3. Для каждой точки сначала вызывается `compute_path_to_pose`. Если путь не найден — мгновенная ошибка `UNREACHABLE`, задача помечается неудачной, робот остаётся в безопасном состоянии.
4. Затем отправляется `navigate_to_pose`; обратная связь Nav2 (оставшаяся дистанция, ETA, число восстановлений) транслируется в `Delivery.Feedback` и `MissionState`.
5. Дерево поведения `aurora_navigate.xml` перепланирует маршрут 1 раз в секунду, поэтому новое препятствие на глобальной карте затрат приводит к объезду другим проходом.

## 7. QoS

| Топик | Надёжность | Долговечность | Глубина | Почему |
|---|---|---|---|---|
| `/scan`, `/aurora/tof/*`, `/odom` | best effort (подписчики) | volatile | 5–10 | сенсорные данные: важна свежесть, а не каждая посылка |
| `/aurora/mission/state` | reliable | transient local | 1 | поздний подписчик сразу получает текущее состояние |
| `/aurora/events` | reliable | transient local | 50 | панель при подключении получает историю событий |
| `/aurora/markers`, `/aurora/trail`, `/map` | reliable | transient local | 1 | «защёлкнутые» данные |
| `/aurora/status`, `/aurora/safety/state` | reliable | volatile | 10 | телеметрия |

## 8. Корректное завершение

Все узлы перехватывают `KeyboardInterrupt` и `ExternalShutdownException`; `safety_monitor` и `world_controller` при остановке публикуют нулевую скорость. Launch-файл перезапускает драйвер лидара (`respawn=True`) — так моделируется супервизор драйверов.

## 9. Профили ULTRA / LIGHT

| | ULTRA | LIGHT |
|---|---|---|
| Мир | 47 тыс. треугольников, грузы на всех ярусах, текстура пола 4K, тени | 8 тыс. треугольников, упрощённые грузы, пол 2K, без теней |
| Освещение | солнце с тенями + 12 прожекторов | солнце + 3 прожектора |
| Камера робота | 640×360, 12 Гц | выключена |
| Лидар | 360 лучей | 240 лучей |
| AMCL | до 1600 частиц | до 700 частиц |
| Контроллер | 20 Гц | 15 Гц |
| Физика | **одинаковая** (шаг 4 мс) | **одинаковая** |
