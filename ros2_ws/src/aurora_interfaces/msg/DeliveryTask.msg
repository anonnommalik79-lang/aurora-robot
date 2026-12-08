# One delivery order: an ordered list of stations to visit.
uint8 STATE_QUEUED=0
uint8 STATE_ACTIVE=1
uint8 STATE_SUCCEEDED=2
uint8 STATE_FAILED=3
uint8 STATE_CANCELED=4

string task_id
string[] stops                 # station names, visited in order
bool return_home               # drive back to the dock afterwards
uint8 priority                 # 0 = normal, higher = more urgent
uint8 state
uint8 stop_index               # index of the stop currently being served
builtin_interfaces/Time created
string source                  # dashboard / service / action / scenario
