# State of the mission manager, published on change and at 2 Hz.
uint8 MODE_IDLE=0
uint8 MODE_NAVIGATING=1
uint8 MODE_PAUSED=2
uint8 MODE_RETURNING=3
uint8 MODE_CHARGING=4
uint8 MODE_EMERGENCY_STOP=5
uint8 MODE_SAFE_STOP=6
uint8 MODE_ERROR=7

std_msgs/Header header
uint8 mode
string mode_name
DeliveryTask task              # empty task_id when idle
string target_station
float32 task_progress          # 0..1 over the whole task
float32 distance_remaining     # metres to the current target (Nav2 feedback)
float32 eta                    # seconds, estimated
uint32 deliveries_completed
uint32 deliveries_failed
uint32 queue_length
uint32 recoveries              # Nav2 recoveries during the current leg
string message
