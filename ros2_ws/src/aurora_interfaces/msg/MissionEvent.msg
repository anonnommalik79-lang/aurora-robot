# Human readable event for the operator log.
uint8 INFO=0
uint8 WARN=1
uint8 ERROR=2

builtin_interfaces/Time stamp
uint8 severity
string source                  # node that raised the event
string code                    # stable machine readable code, e.g. TASK_ACCEPTED
string message
