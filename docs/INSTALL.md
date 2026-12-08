# Установка

## 1. Ubuntu 24.04 (основная платформа)

Требования: Ubuntu 24.04 LTS, 4 ядра, 8 ГБ ОЗУ (для ULTRA желательно 16 ГБ и дискретная/современная встроенная графика с OpenGL ≥ 3.3), ~6 ГБ на диске.

### 1.1. ROS 2 Jazzy

По официальной инструкции https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html:

```bash
sudo apt update && sudo apt install -y software-properties-common curl
sudo add-apt-repository universe
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F\" '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo $VERSION_CODENAME)_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
```

### 1.2. Пакеты проекта (Gazebo Harmonic ставится вместе с `ros-jazzy-ros-gz`)

```bash
sudo apt install -y \
  ros-jazzy-ros-base ros-jazzy-rviz2 ros-jazzy-nav2-rviz-plugins \
  ros-jazzy-navigation2 ros-jazzy-ros-gz ros-jazzy-xacro \
  ros-jazzy-robot-state-publisher ros-jazzy-joint-state-publisher-gui \
  ros-dev-tools python3-pil python3-numpy python3-pytest
```

Пара ROS 2 Jazzy + Gazebo Harmonic — официально рекомендуемая комбинация (https://gazebosim.org/docs/harmonic/ros_installation).

### 1.3. Сборка

```bash
git clone <repo> aurora && cd aurora/ros2_ws
source /opt/ros/jazzy/setup.bash
rosdep update && rosdep install --from-paths src --ignore-src -y
colcon build --symlink-install
source install/setup.bash
```

### 1.4. Запуск

```bash
ros2 launch aurora_bringup aurora.launch.py                  # ULTRA
ros2 launch aurora_bringup aurora.launch.py profile:=light   # LIGHT
```

Панель: http://localhost:8080. Первый запуск Gazebo может занять 30–60 с (компиляция шейдеров).

## 2. Windows 10/11 через WSL2

Проверено на Windows 11, WSL 2.7.3, WSLg 1.0.73, Intel UHD Graphics, 8 ГБ ОЗУ.

```powershell
wsl --install Ubuntu-24.04 --name AuroraROS --location D:\WSL\AuroraROS
```

Если установка обрывается с ошибкой `Wsl/InstallDistro/0x80072efe` (разрыв соединения при скачивании), скачайте образ вручную и установите из файла:

```powershell
curl.exe -L -C - -o D:\WSL\ubuntu-24.04.wsl https://releases.ubuntu.com/24.04.5/ubuntu-24.04.5-wsl-amd64.wsl
wsl --install --from-file D:\WSL\ubuntu-24.04.wsl --name AuroraROS --location D:\WSL\AuroraROS
```

Далее внутри Ubuntu — шаги раздела 1. Окна Gazebo и RViz открываются через WSLg; панель открывается в браузере Windows по адресу http://localhost:8080.

**Ограничения WSL2:**

* Графика идёт через слой D3D12 (Mesa `d3d12`). Gazebo ULTRA на встроенной графике работает, но с real-time factor ниже 1.0; для слабых ноутбуков используйте `profile:=light` или `gui:=false` (сервер Gazebo без окна, рендеринг датчиков продолжается).
* По умолчанию WSL получает 50 % ОЗУ. При 8 ГБ ОЗУ ULTRA с окнами Gazebo и RViz близок к пределу — закройте лишние программы либо увеличьте лимит в `%UserProfile%\.wslconfig` (`[wsl2] memory=6GB`).
* Если окно Gazebo чёрное: `export LIBGL_ALWAYS_SOFTWARE=1` (программный рендеринг, медленно, но стабильно).

## 3. Docker (Linux-хост)

```bash
cd docker
docker compose build
xhost +local:docker           # для окон Gazebo/RViz
docker compose up
```

Образ основан на `osrf/ros:jazzy-desktop` и содержит все зависимости. GPU-ускорение в Docker доступно на Linux-хосте с проброшенным `/dev/dri`; на Windows/macOS Docker Desktop не даёт OpenGL-ускорения для Gazebo — используйте WSL2 (раздел 2) либо `gui:=false`.

## 4. Только браузерное превью

Не требует ROS:

```bash
python3 -m http.server 8000     # в корне репозитория
```

Открыть http://localhost:8000/preview/ (3D) или http://localhost:8000/ros2_ws/src/aurora_dashboard/web/?demo=1 (панель в демо-режиме).

## 5. Тесты

```bash
cd ros2_ws
colcon test --packages-select aurora_core aurora_dashboard aurora_description aurora_bringup
colcon test-result --verbose
# интеграционные сценарии при запущенной системе:
ros2 run aurora_simulation scenario all
```
