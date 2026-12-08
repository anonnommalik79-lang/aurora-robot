"""Safety monitor: last element of the velocity chain and sensor watchdog.

  /cmd_vel_smoothed (Nav2) --> [safety gate] --> /cmd_vel (base)

* protective and warning fields built from the lidar and the bumper ToF sensors
* watchdog on lidar, ToF and odometry streams -> SENSOR_FAULT, zero velocity
* latched emergency stop with a guarded reset (/aurora/safety/emergency_stop)
"""
import math

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

from aurora_interfaces.msg import SafetyState
from aurora_interfaces.srv import EmergencyStop
from aurora_core.events import EventLog
from aurora_core.logic.geometry import scan_to_points
from aurora_core.logic.safety_logic import (EMERGENCY_STOP, LEVEL_NAMES, PROTECTIVE_STOP, SENSOR_FAULT,
                                            SafetyConfig, SafetyGate, Watchdog)


class SafetyMonitor(Node):
    def __init__(self):
        super().__init__("safety_monitor")
        p = lambda n, d: self.declare_parameter(n, d).value  # noqa: E731
        self.cfg = SafetyConfig(
            front=p("footprint.front", 0.39), rear=p("footprint.rear", 0.39),
            half_width=p("footprint.half_width", 0.29),
            stop_distance=p("fields.stop_distance", 0.28), release_distance=p("fields.release_distance", 0.4),
            slow_distance=p("fields.slow_distance", 1.2), min_scale=p("fields.min_scale", 0.25),
            max_linear=p("limits.max_linear", 0.7), max_angular=p("limits.max_angular", 1.2))
        self.mounts = {
            "lidar": (p("mounts.lidar", [0.27, 0.0, 0.0])),
            "tof_front": (p("mounts.tof_front", [0.392, 0.0, 0.0])),
            "tof_rear": (p("mounts.tof_rear", [-0.392, 0.0, math.pi])),
        }
        self.reset_max_speed = p("reset_max_speed", 0.02)
        self.startup_grace = p("startup_grace", 20.0)
        self.cmd_timeout = p("cmd_timeout", 0.5)
        self.lidar_stride = int(p("lidar_stride", 1))
        self.watchdog = Watchdog({"lidar": p("timeouts.lidar", 0.6), "tof_front": p("timeouts.tof", 0.6),
                                  "tof_rear": p("timeouts.tof", 0.6), "odom": p("timeouts.odom", 0.5)})
        self.gate = SafetyGate(self.cfg)
        self.events = EventLog(self, "safety_monitor")

        self.points = {"lidar": [], "tof_front": [], "tof_rear": []}
        self.estop = False
        self.estop_reason = ""
        self.cmd_in = Twist()
        self.cmd_stamp = None
        self.odom_v = 0.0
        self.start_time = None
        self.last_level = 0
        self.decision = None

        self.pub_cmd = self.create_publisher(Twist, "/cmd_vel", 10)
        self.pub_state = self.create_publisher(SafetyState, "/aurora/safety/state", 10)
        self.create_subscription(LaserScan, "/scan", lambda m: self._on_scan("lidar", m), qos_profile_sensor_data)
        self.create_subscription(LaserScan, "/aurora/tof/front", lambda m: self._on_scan("tof_front", m),
                                 qos_profile_sensor_data)
        self.create_subscription(LaserScan, "/aurora/tof/rear", lambda m: self._on_scan("tof_rear", m),
                                 qos_profile_sensor_data)
        self.create_subscription(Odometry, "/odom", self._on_odom, qos_profile_sensor_data)
        self.create_subscription(Twist, "/cmd_vel_smoothed", self._on_cmd, 10)
        self.create_service(EmergencyStop, "/aurora/safety/emergency_stop", self._srv_estop)
        self.create_timer(0.05, self._tick)
        self.get_logger().info("safety gate active: /cmd_vel_smoothed -> /cmd_vel")

    def _now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def _on_scan(self, name, msg: LaserScan):
        mx, my, myaw = self.mounts[name]
        stride = self.lidar_stride if name == "lidar" else 1
        self.points[name] = scan_to_points(msg.ranges, msg.angle_min, msg.angle_increment,
                                           msg.range_min, msg.range_max, mx, my, myaw, stride)
        self.watchdog.feed(name, self._now())

    def _on_odom(self, msg: Odometry):
        self.odom_v = msg.twist.twist.linear.x
        self.watchdog.feed("odom", self._now())

    def _on_cmd(self, msg: Twist):
        self.cmd_in = msg
        self.cmd_stamp = self._now()
        self._evaluate_and_publish()

    def _tick(self):
        now = self._now()
        if now <= 0.0:
            return
        if self.start_time is None:
            self.start_time = now
        if self.cmd_stamp is None or now - self.cmd_stamp > self.cmd_timeout:
            self.cmd_in = Twist()
        self._evaluate_and_publish(publish_cmd=self.cmd_stamp is None or now - self.cmd_stamp > 0.1)

    def _evaluate_and_publish(self, publish_cmd=True):
        now = self._now()
        grace = (self.start_time or now) + self.startup_grace
        faults = self.watchdog.faults(now, grace_until=grace)
        pts = self.points["lidar"] + self.points["tof_front"] + self.points["tof_rear"]
        dec = self.gate.evaluate(pts, self.cmd_in.linear.x, self.cmd_in.angular.z, faults, self.estop)
        self.decision = dec
        if publish_cmd:
            out = Twist()
            out.linear.x, out.angular.z = dec.linear, dec.angular
            self.pub_cmd.publish(out)
        if dec.level != self.last_level:
            self._log_transition(self.last_level, dec)
            self.last_level = dec.level
        st = SafetyState()
        st.header.stamp = self.get_clock().now().to_msg()
        st.header.frame_id = "base_link"
        st.level = dec.level
        st.level_name = LEVEL_NAMES[dec.level]
        st.reason = dec.reason if not self.estop else f"emergency stop: {self.estop_reason}"
        st.speed_limit = float(dec.speed_limit)
        st.min_obstacle_distance = float(dec.min_distance) if math.isfinite(dec.min_distance) else float("inf")
        st.min_obstacle_bearing = float(dec.bearing)
        st.estop_latched = self.estop
        st.lidar_ok = "lidar" not in faults
        st.tof_front_ok = "tof_front" not in faults
        st.tof_rear_ok = "tof_rear" not in faults
        st.odom_ok = "odom" not in faults
        age = self.watchdog.age("lidar", now)
        st.lidar_age = float(age) if math.isfinite(age) else -1.0
        self.pub_state.publish(st)

    def _log_transition(self, old, dec):
        if dec.level >= PROTECTIVE_STOP:
            fn = self.events.error if dec.level >= SENSOR_FAULT else self.events.warn
            fn(LEVEL_NAMES[dec.level], dec.reason)
        elif old >= PROTECTIVE_STOP:
            self.events.info("SAFETY_CLEAR", f"{LEVEL_NAMES[old]} cleared")

    def _srv_estop(self, req, resp):
        if req.engage:
            if not self.estop:
                self.estop = True
                self.estop_reason = req.reason or f"requested by {req.source or 'operator'}"
                self.events.error("ESTOP_ENGAGED", f"emergency stop by {req.source or 'operator'}: {req.reason}")
                self.pub_cmd.publish(Twist())
            resp.success, resp.latched, resp.message = True, True, "emergency stop latched"
            return resp
        if not self.estop:
            resp.success, resp.latched, resp.message = True, False, "emergency stop was not active"
            return resp
        if abs(self.odom_v) > self.reset_max_speed:
            resp.success, resp.latched = False, True
            resp.message = f"reset refused: robot still moving ({self.odom_v:.2f} m/s)"
            return resp
        faults = self.watchdog.faults(self._now())
        if faults:
            resp.success, resp.latched = False, True
            resp.message = "reset refused: sensor fault " + ", ".join(faults)
            return resp
        self.estop = False
        self.events.warn("ESTOP_RESET", f"emergency stop reset by {req.source or 'operator'}")
        resp.success, resp.latched, resp.message = True, False, "reset - motion stays locked until RESUME"
        return resp

    def stop_robot(self):
        self.pub_cmd.publish(Twist())


def main(args=None):
    rclpy.init(args=args)
    node = SafetyMonitor()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        try:
            node.stop_robot()
        except Exception:  # context may already be shut down
            pass
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
