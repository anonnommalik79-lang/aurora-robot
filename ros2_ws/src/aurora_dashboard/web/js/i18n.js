// AURORA CONTROL - interface strings (Kazakh / Russian / English)
export const LANGS = ["kk", "ru", "en"];
export const LANG_LABEL = { kk: "ҚАЗ", ru: "РУС", en: "ENG" };

const T = {
  subtitle: ["AURORA-01 · W1 ақылды қоймасы", "AURORA-01 · умный склад W1", "AURORA-01 · smart warehouse W1"],
  live: ["ROS 2 · ТІКЕЛЕЙ", "ROS 2 · ОНЛАЙН", "ROS 2 · LIVE"],
  offline: ["БАЙЛАНЫС ЖОҚ", "НЕТ СВЯЗИ", "DISCONNECTED"],
  demo: ["ОФЛАЙН ДЕМО", "ОФЛАЙН-ДЕМО", "OFFLINE DEMO"],
  demo_banner: ["Браузердегі демо-модель. Нақты деректер — ROS 2 + Gazebo іске қосылғанда.",
    "Демо-модель в браузере. Реальные данные — при запуске ROS 2 + Gazebo.",
    "Browser demo model. Live data appears when ROS 2 + Gazebo are running."],
  sim_time: ["Сим. уақыты", "Время симуляции", "Sim time"],
  rtf: ["RTF", "RTF", "RTF"],
  estop: ["АПАТТЫҚ ТОҚТАТУ", "АВАРИЙНЫЙ СТОП", "EMERGENCY STOP"],
  estop_reset: ["ТОҚТАТУДЫ АЛУ", "СБРОС АВАРИИ", "RESET E-STOP"],
  robot: ["Робот", "Робот", "Robot"],
  mission: ["Миссия", "Миссия", "Mission"],
  control: ["Басқару", "Управление", "Control"],
  telemetry: ["Телеметрия", "Телеметрия", "Telemetry"],
  camera: ["Борттық камера", "Бортовая камера", "Onboard camera"],
  camera_off: ["LIGHT профилінде камера өшірулі", "Камера выключена в профиле LIGHT", "Camera disabled in LIGHT profile"],
  nodes: ["ROS 2 түйіндері", "Узлы ROS 2", "ROS 2 nodes"],
  events: ["Оқиғалар журналы", "Журнал событий", "Event log"],
  map: ["Қойма картасы", "Карта склада", "Warehouse map"],
  battery: ["Батарея", "Батарея", "Battery"],
  speed: ["Жылдамдық", "Скорость", "Speed"],
  safety: ["Қауіпсіздік", "Безопасность", "Safety"],
  position: ["Орны", "Позиция", "Position"],
  localization: ["Локализация", "Локализация", "Localization"],
  odometer: ["Жүрілген жол", "Пробег", "Odometer"],
  power: ["Қуат", "Мощность", "Power"],
  voltage: ["Кернеу", "Напряжение", "Voltage"],
  current: ["Ток", "Ток", "Current"],
  limit: ["шек", "лимит", "limit"],
  obstacle: ["Кедергі", "Препятствие", "Obstacle"],
  task: ["Тапсырма", "Задача", "Task"],
  no_task: ["Белсенді тапсырма жоқ", "Нет активной задачи", "No active task"],
  progress: ["Орындалуы", "Прогресс", "Progress"],
  remaining: ["Қалған жол", "Осталось", "Remaining"],
  eta: ["Келу уақыты", "Прибытие через", "ETA"],
  completed: ["Орындалды", "Выполнено", "Delivered"],
  failed: ["Сәтсіз", "Неудачно", "Failed"],
  queue: ["Кезек", "Очередь", "Queue"],
  destination: ["Межелі нүкте", "Точка назначения", "Destination"],
  single: ["Бір нүкте", "Одна точка", "Single stop"],
  route: ["Маршрут құру", "Построить маршрут", "Build route"],
  return_home: ["Соңында базаға қайту", "Вернуться на базу в конце", "Return to dock afterwards"],
  launch: ["Миссияны бастау", "Запустить миссию", "Launch mission"],
  go: ["Жіберу", "Отправить", "Send"],
  clear: ["Тазалау", "Очистить", "Clear"],
  pause: ["Кідірту", "Пауза", "Pause"],
  resume: ["Жалғастыру", "Продолжить", "Resume"],
  home: ["Базаға", "На базу", "Return home"],
  cancel: ["Болдырмау", "Отменить", "Cancel"],
  sim_tools: ["Симуляция · ақауларды енгізу", "Симуляция · ввод неисправностей", "Simulation · fault injection"],
  sim_note: ["Тек сынақ үшін: әсер Gazebo әлемінде болады", "Только для испытаний: действует в мире Gazebo",
    "Testing only: acts on the Gazebo world"],
  f_obstacle: ["Кедергі қою", "Поставить препятствие", "Drop obstacle"],
  f_obstacle_off: ["Кедергіні алу", "Убрать препятствие", "Remove obstacle"],
  f_lidar: ["Лидар ақауы", "Отказ лидара", "Lidar failure"],
  f_drain: ["Батарея ×60", "Разряд ×60", "Battery drain ×60"],
  f_drain_off: ["Қалыпты шығын", "Нормальный расход", "Normal drain"],
  f_forklift: ["Автотиегіш", "Погрузчик", "Forklift"],
  layers: ["Қабаттар", "Слои", "Layers"],
  l_scan: ["Лидар", "Лидар", "Lidar"],
  l_plan: ["Маршрут", "Маршрут", "Route"],
  l_trail: ["Із", "След", "Trail"],
  l_obst: ["Кедергілер", "Препятствия", "Obstacles"],
  l_zones: ["Аймақтар", "Зоны", "Zones"],
  follow: ["Бақылау", "Следовать", "Follow"],
  fit: ["Толық көрініс", "Весь склад", "Fit"],
  chart_speed: ["Жылдамдық, м/с", "Скорость, м/с", "Speed, m/s"],
  chart_energy: ["Қуат, Вт · заряд, %", "Мощность, Вт · заряд, %", "Power, W · charge, %"],
  measured: ["өлшенген", "измеренная", "measured"],
  commanded: ["команда", "команда", "commanded"],
  host: ["Хост", "Хост", "Host"],
  topics: ["Топиктер", "Топики", "Topics"],
  m_IDLE: ["КҮТУДЕ", "ОЖИДАНИЕ", "IDLE"],
  m_NAVIGATING: ["ҚОЗҒАЛЫСТА", "В ДВИЖЕНИИ", "NAVIGATING"],
  m_PAUSED: ["КІДІРТІЛДІ", "ПАУЗА", "PAUSED"],
  m_RETURNING: ["БАЗАҒА ҚАЙТУДА", "ВОЗВРАТ НА БАЗУ", "RETURNING"],
  m_CHARGING: ["ЗАРЯДТАЛУДА", "ЗАРЯДКА", "CHARGING"],
  m_EMERGENCY_STOP: ["АПАТТЫҚ ТОҚТАУ", "АВАРИЙНЫЙ СТОП", "EMERGENCY STOP"],
  m_SAFE_STOP: ["ҚАУІПСІЗ ТОҚТАУ", "БЕЗОПАСНАЯ ОСТАНОВКА", "SAFE STOP"],
  m_ERROR: ["ҚАТЕ", "ОШИБКА", "ERROR"],
  s_OK: ["ҚАЛЫПТЫ", "НОРМА", "NORMAL"],
  s_WARNING: ["ЖЫЛДАМДЫҚ ШЕКТЕЛДІ", "СКОРОСТЬ ОГРАНИЧЕНА", "SPEED LIMITED"],
  s_PROTECTIVE_STOP: ["ҚОРҒАНЫС ТОҚТАУЫ", "ЗАЩИТНЫЙ СТОП", "PROTECTIVE STOP"],
  s_SENSOR_FAULT: ["ДАТЧИК АҚАУЫ", "ОТКАЗ ДАТЧИКА", "SENSOR FAULT"],
  s_EMERGENCY_STOP: ["АПАТТЫҚ ТОҚТАУ", "АВАРИЙНЫЙ СТОП", "EMERGENCY STOP"],
  charging: ["зарядталуда", "заряжается", "charging"],
  localized_ok: ["сенімді", "уверенная", "locked"],
  localized_no: ["жоқ", "нет", "lost"],
  door_open: ["ашық", "открыта", "open"],
  door_closed: ["жабық", "закрыта", "closed"],
  sent: ["Жіберілді", "Отправлено", "Sent"],
  route_empty: ["Маршрутқа станция қосыңыз", "Добавьте станции в маршрут", "Add stations to the route"],
  confirm_estop: ["Апаттық тоқтатуды алу керек пе? Робот қозғалмай тұруы тиіс.",
    "Сбросить аварийный стоп? Робот должен стоять неподвижно.",
    "Reset the emergency stop? The robot must be standing still."],
};

let current = localStorage.getItem("aurora.lang") || "ru";

export function setLang(lang) {
  current = LANGS.includes(lang) ? lang : "ru";
  localStorage.setItem("aurora.lang", current);
  document.documentElement.lang = current;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => { el.title = t(el.dataset.i18nTitle); });
}

export function lang() { return current; }

export function t(key) {
  const row = T[key];
  if (!row) return key;
  return row[LANGS.indexOf(current)] ?? row[2];
}
