# Output of safety_monitor (10 Hz).
uint8 LEVEL_OK=0
uint8 LEVEL_WARNING=1          # obstacle in the warning field, speed reduced
uint8 LEVEL_PROTECTIVE_STOP=2  # obstacle in the protective field, auto release
uint8 LEVEL_SENSOR_FAULT=3     # a safety sensor stopped publishing
uint8 LEVEL_EMERGENCY_STOP=4   # latched, needs an explicit reset

std_msgs/Header header
uint8 level
string level_name
string reason
float32 speed_limit            # m/s currently allowed by the gate
float32 min_obstacle_distance  # m from the robot outline, inf if nothing seen
float32 min_obstacle_bearing   # rad in base_link
bool estop_latched
bool lidar_ok
bool tof_front_ok
bool tof_rear_ok
bool odom_ok
float32 lidar_age              # s since the last scan
