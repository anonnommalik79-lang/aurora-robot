# Aggregated robot telemetry (telemetry_manager, 10 Hz). Everything here is
# computed from live simulation data: TF, odometry, battery, mission and safety.
std_msgs/Header header

# pose in the map frame
float64 x
float64 y
float64 yaw
bool localized
float32 localization_error     # sqrt of the AMCL x/y covariance trace

# motion
float32 linear_velocity        # measured, odometry
float32 angular_velocity
float32 commanded_linear       # after the safety gate
float32 commanded_angular
float32 odometer               # metres driven since start-up

# energy
float32 battery_percent
float32 battery_voltage
float32 battery_current        # A, positive = discharging
float32 power                  # W
bool charging

# mission
uint8 mode                     # MissionState.MODE_*
string mode_name
string task_id
string target_station
float32 task_progress
float32 distance_remaining
uint32 deliveries_completed
uint32 deliveries_failed

# safety
uint8 safety_level             # SafetyState.LEVEL_*
string safety_reason
float32 speed_limit
float32 min_obstacle_distance
