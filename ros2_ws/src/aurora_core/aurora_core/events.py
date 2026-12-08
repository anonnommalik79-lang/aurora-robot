"""Operator event log shared by all AURORA nodes (/aurora/events)."""
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

from aurora_interfaces.msg import MissionEvent

EVENT_QOS = QoSProfile(depth=50, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                       reliability=ReliabilityPolicy.RELIABLE)


class EventLog:
    def __init__(self, node, source: str):
        self.node = node
        self.source = source
        self.pub = node.create_publisher(MissionEvent, "/aurora/events", EVENT_QOS)

    def _emit(self, severity: int, code: str, message: str):
        msg = MissionEvent()
        msg.stamp = self.node.get_clock().now().to_msg()
        msg.severity = severity
        msg.source = self.source
        msg.code = code
        msg.message = message
        self.pub.publish(msg)
        log = self.node.get_logger()
        text = f"[{code}] {message}"
        (log.info if severity == 0 else log.warn if severity == 1 else log.error)(text)

    def info(self, code, message):
        self._emit(MissionEvent.INFO, code, message)

    def warn(self, code, message):
        self._emit(MissionEvent.WARN, code, message)

    def error(self, code, message):
        self._emit(MissionEvent.ERROR, code, message)
