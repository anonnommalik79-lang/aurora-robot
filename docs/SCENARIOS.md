# Демонстрационные и аварийные сценарии

Каждый сценарий можно запустить тремя способами:

1. **Автоматически с проверкой**: `ros2 run aurora_simulation scenario <буква>` — скрипт сам отправляет команды через интерфейсы системы и проверяет, что система ответила правильно (PASS/FAIL, отчёт в `~/.ros/aurora_scenarios/`).
2. **Из панели AURORA CONTROL**: блоки «Управление» и «Симуляция · ввод неисправностей».
3. **Вручную из терминала**: команды указаны ниже.

Перед запуском: `ros2 launch aurora_bringup aurora.launch.py` и подождать, пока в панели все узлы станут зелёными (≈ 20–40 с).

---

## A. NORMAL DELIVERY — обычная доставка

![концепт](../media/concept/05_robot_cargo.jpg)

```bash
ros2 run aurora_simulation scenario A
# или
ros2 action send_goal --feedback /aurora/delivery aurora_interfaces/action/Delivery "{stops: [RACK_A, DISPATCH_2]}"
```

**Ожидаемо:** режим `NAVIGATING`, на карте голубой маршрут, робот плавно разгоняется до 0.7 м/с, поворачивает на месте перед узкими местами, автоматическая дверь D1 открывается при приближении. На `RACK_A` — остановка 3 с («погрузка»), затем `DISPATCH_2`. Результат действия `success: true`, счётчик «Выполнено» +1.

## B. DYNAMIC OBSTACLE — препятствие и перестроение маршрута

![концепт](../media/concept/08_obstacle_scene.jpg)

```bash
ros2 run aurora_simulation scenario B
# вручную: отправить заказ, затем
ros2 service call /aurora/sim/inject_fault aurora_interfaces/srv/InjectFault "{fault: obstacle, active: true}"
```

**Ожидаемо:** тележка с паллетой появляется на маршруте в 2.4 м перед роботом. Лидар видит её → уровень `WARNING` (скорость снижается), при приближении ближе 0.28 м — `PROTECTIVE_STOP`. Препятствие попадает в карту затрат, дерево поведения перепланирует путь (1 Гц) — робот уходит в соседний проход и завершает доставку. В панели препятствие выделено оранжевой рамкой.

## C. LOW BATTERY — низкий заряд

![концепт](../media/concept/07_charging_dock.jpg)

```bash
ros2 run aurora_simulation scenario C
# вручную: ускорить расход в 60 раз
ros2 param set /battery_manager drain_multiplier 60.0
```

**Ожидаемо:** заряд быстро падает; при 20 % событие `LOW_BATTERY`, текущая задача откладывается (возвращается в начало очереди), робот едет на док `HOME_DOCK` (`RETURNING`), встаёт на индукционную площадку → `CHARGING`, заряд растёт. После 80 % отложенная задача продолжается автоматически.

## D. EMERGENCY STOP — аварийная остановка

![концепт](../media/concept/09_estop_scene.jpg)

```bash
ros2 run aurora_simulation scenario D
# вручную:
ros2 service call /aurora/safety/emergency_stop aurora_interfaces/srv/EmergencyStop "{engage: true, source: cli, reason: demo}"
ros2 service call /aurora/mission/command aurora_interfaces/srv/MissionCommand "{command: 1}"        # будет отклонено
ros2 service call /aurora/safety/emergency_stop aurora_interfaces/srv/EmergencyStop "{engage: false, source: cli}"
ros2 service call /aurora/mission/command aurora_interfaces/srv/MissionCommand "{command: 1}"        # RESUME
```

В панели: красная кнопка «АВАРИЙНЫЙ СТОП» или пробел.

**Ожидаемо:** скорость на колёсах обнуляется сразу (ограничение торможения DiffDrive ≈ 1.5 м/с²), режим `EMERGENCY_STOP`, светодиодная лента мигает красным. `RESUME` отклоняется, пока защёлка активна. Сброс принимается только когда робот стоит; после сброса режим `PAUSED` — движение заблокировано до явного `RESUME` оператора.

## E. SENSOR FAILURE — отказ датчика

```bash
ros2 run aurora_simulation scenario E
# вручную:
ros2 service call /aurora/sim/inject_fault aurora_interfaces/srv/InjectFault "{fault: lidar_dropout, active: true}"
```

**Ожидаемо:** процесс драйвера лидара (`lidar_bridge`) завершается, данные `/scan` перестают приходить. Через 0.6 с watchdog `safety_monitor` объявляет `SENSOR_FAULT`, скорость 0, миссия переходит в `SAFE_STOP`. Launch-супервизор перезапускает драйвер через 8 с; когда данные возвращаются, режим становится `PAUSED`, оператор подтверждает `RESUME` — доставка продолжается.

## F. UNREACHABLE GOAL — недостижимая цель

```bash
ros2 run aurora_simulation scenario F
# вручную:
ros2 service call /aurora/set_destination aurora_interfaces/srv/SetDestination "{station: HAZMAT_CAGE}"
```

**Ожидаемо:** станция `HAZMAT_CAGE` находится внутри закрытой клетки опасных грузов. `mission_manager` до начала движения запрашивает у планировщика путь (`compute_path_to_pose`), получает отказ и сразу публикует событие `UNREACHABLE`; задача помечается неудачной (счётчик «Неудачно» +1), робот остаётся неподвижным в `IDLE` и готов к следующему заказу.

---

## Все сценарии подряд

```bash
ros2 run aurora_simulation scenario all
```

Итоговая таблица печатается в конце и сохраняется в `~/.ros/aurora_scenarios/scenario_*.json`. Результаты прогонов приведены в [TEST_REPORT.md](TEST_REPORT.md).
