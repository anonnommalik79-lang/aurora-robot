"""Diagnostics manager: node liveness, topic rates, TF health and host load.

Publishes diagnostic_msgs/DiagnosticArray on /diagnostics (1 Hz). Every value
is measured: message counters on the real topics, the ROS graph, TF lookups,
/proc on the host and the simulation clock versus wall time.
"""
import os
import time

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from nav_msgs.msg import Odometry
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState, Imu, LaserScan
from tf2_ros import Buffer, TransformException, TransformListener

from aurora_interfaces.msg import RobotStatus, SafetyState

OK, WARN, ERROR = DiagnosticStatus.OK, DiagnosticStatus.WARN, DiagnosticStatus.ERROR

TOPICS = {
    # name: (type, expected Hz, qos)
    "/scan": (LaserScan, 10.0, qos_profile_sensor_data),
    "/aurora/tof/front": (LaserScan, 15.0, qos_profile_sensor_data),
    "/aurora/tof/rear": (LaserScan, 15.0, qos_profile_sensor_data),
    "/odom": (Odometry, 30.0, qos_profile_sensor_data),
    "/aurora/imu": (Imu, 50.0, qos_profile_sensor_data),
    "/aurora/battery": (BatteryState, 2.0, 10),
    "/aurora/safety/state": (SafetyState, 20.0, 10),
    "/aurora/status": (RobotStatus, 10.0, 10),
}


def _kv(k, v):
    return KeyValue(key=str(k), value=str(v))


class DiagnosticsManager(Node):
    def __init__(self):
        super().__init__("diagnostics_manager")
        self.expected_nodes = self.declare_parameter("expected_nodes", [
            "mission_manager", "safety_monitor", "battery_manager", "telemetry_manager",
            "dashboard_bridge", "world_controller", "robot_state_publisher", "amcl", "map_server",
            "controller_server", "planner_server", "bt_navigator", "behavior_server", "velocity_smoother",
        ]).value
        self.counts = {t: 0 for t in TOPICS}
        self.window_start = time.monotonic()
        self.rates = {t: 0.0 for t in TOPICS}
        self.sim_ref = None
        self.rtf = 0.0
        self.cpu_prev = self._cpu_times()
        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        for topic, (typ, _, qos) in TOPICS.items():
            self.create_subscription(typ, topic, lambda _m, t=topic: self._count(t), qos)
        self.pub = self.create_publisher(DiagnosticArray, "/diagnostics", 10)
        self.create_timer(1.0, self._publish)

    def _count(self, topic):
        self.counts[topic] += 1

    @staticmethod
    def _cpu_times():
        try:
            with open("/proc/stat") as f:
                vals = [int(v) for v in f.readline().split()[1:]]
            return sum(vals), vals[3] + vals[4]
        except OSError:
            return None

    def _host(self):
        cpu = None
        now = self._cpu_times()
        if now and self.cpu_prev:
            total, idle = now[0] - self.cpu_prev[0], now[1] - self.cpu_prev[1]
            cpu = 100.0 * (1.0 - idle / total) if total > 0 else 0.0
        self.cpu_prev = now
        mem = None
        try:
            info = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    k, v = line.split(":")
                    info[k] = int(v.split()[0])
            mem = 100.0 * (1.0 - info["MemAvailable"] / info["MemTotal"])
        except (OSError, KeyError, ValueError):
            pass
        return cpu, mem

    def _publish(self):
        wall = time.monotonic()
        span = wall - self.window_start
        for t in TOPICS:
            self.rates[t] = self.counts[t] / span if span > 0 else 0.0
            self.counts[t] = 0
        self.window_start = wall
        sim = self.get_clock().now().nanoseconds * 1e-9
        if self.sim_ref is not None and wall > self.sim_ref[1]:
            self.rtf = (sim - self.sim_ref[0]) / (wall - self.sim_ref[1])
        self.sim_ref = (sim, wall)

        arr = DiagnosticArray()
        arr.header.stamp = self.get_clock().now().to_msg()
        # topics
        for topic, (_, expected, _) in TOPICS.items():
            rate = self.rates[topic]
            # rates are measured in wall time; scale the expectation by the real-time factor
            exp = expected * max(0.05, min(1.0, self.rtf if self.rtf > 0 else 1.0))
            level = OK if rate >= 0.6 * exp else WARN if rate > 0 else ERROR
            msg = "ok" if level == OK else "low rate" if level == WARN else "no data"
            arr.status.append(DiagnosticStatus(level=level, name=f"topic {topic}", hardware_id="aurora-01",
                                               message=msg, values=[_kv("rate_hz", f"{rate:.1f}"),
                                                                    _kv("expected_hz", f"{expected:.0f}")]))
        # nodes
        alive = {n for n, _ in self.get_node_names_and_namespaces()}
        for node in self.expected_nodes:
            up = node in alive
            arr.status.append(DiagnosticStatus(level=OK if up else ERROR, name=f"node {node}",
                                               hardware_id="aurora-01", message="running" if up else "missing"))
        # tf chain
        for parent, child in (("map", "odom"), ("odom", "base_footprint"), ("base_link", "lidar_link")):
            try:
                tr = self.tf.lookup_transform(parent, child, rclpy.time.Time())
                stamp = tr.header.stamp.sec + tr.header.stamp.nanosec * 1e-9
                age = sim - stamp if stamp > 0 else 0.0
                level = OK if age < 1.5 else WARN
                arr.status.append(DiagnosticStatus(level=level, name=f"tf {parent}->{child}", hardware_id="aurora-01",
                                                   message="ok" if level == OK else "stale",
                                                   values=[_kv("age_s", f"{age:.2f}")]))
            except TransformException as exc:
                arr.status.append(DiagnosticStatus(level=ERROR, name=f"tf {parent}->{child}", hardware_id="aurora-01",
                                                   message=str(exc)[:120]))
        cpu, mem = self._host()
        vals = [_kv("real_time_factor", f"{self.rtf:.2f}"), _kv("pid", os.getpid())]
        if cpu is not None:
            vals.append(_kv("cpu_percent", f"{cpu:.0f}"))
        if mem is not None:
            vals.append(_kv("memory_percent", f"{mem:.0f}"))
        level = OK if (mem or 0) < 90 and self.rtf > 0.5 else WARN
        arr.status.append(DiagnosticStatus(level=level, name="host", hardware_id="sim-host",
                                           message=f"RTF {self.rtf:.2f}", values=vals))
        self.pub.publish(arr)


def main(args=None):
    rclpy.init(args=args)
    node = DiagnosticsManager()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
