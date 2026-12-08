"""Telemetry manager: fuses TF, odometry, battery, mission and safety data
into one RobotStatus message (10 Hz) and keeps the driven trail."""
import math

import rclpy
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, Twist
from nav_msgs.msg import Odometry, Path
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import BatteryState
from tf2_ros import Buffer, TransformException, TransformListener

from aurora_interfaces.msg import MissionState, RobotStatus, SafetyState
from aurora_core.logic.geometry import distance, yaw_from_quaternion

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL, reliability=ReliabilityPolicy.RELIABLE)


class TelemetryManager(Node):
    def __init__(self):
        super().__init__("telemetry_manager")
        self.rate = self.declare_parameter("rate", 10.0).value
        self.trail_spacing = self.declare_parameter("trail_spacing", 0.15).value
        self.trail_max = int(self.declare_parameter("trail_max_points", 3000).value)
        self.odom = None
        self.cmd = Twist()
        self.battery = None
        self.mission = None
        self.safety = None
        self.cov = None
        self.odometer = 0.0
        self.last_odom_xy = None
        self.trail = Path()
        self.trail.header.frame_id = "map"
        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)

        self.pub = self.create_publisher(RobotStatus, "/aurora/status", 10)
        self.trail_pub = self.create_publisher(Path, "/aurora/trail", LATCHED)
        self.create_subscription(Odometry, "/odom", self._on_odom, qos_profile_sensor_data)
        self.create_subscription(Twist, "/cmd_vel", lambda m: setattr(self, "cmd", m), 10)
        self.create_subscription(BatteryState, "/aurora/battery", lambda m: setattr(self, "battery", m), 10)
        self.create_subscription(MissionState, "/aurora/mission/state", lambda m: setattr(self, "mission", m), LATCHED)
        self.create_subscription(SafetyState, "/aurora/safety/state", lambda m: setattr(self, "safety", m), 10)
        self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self._on_amcl, LATCHED)
        self.create_timer(1.0 / self.rate, self._publish)
        self.create_timer(1.0, lambda: self.trail_pub.publish(self.trail))

    def _on_odom(self, msg: Odometry):
        self.odom = msg
        p = msg.pose.pose.position
        if self.last_odom_xy is not None:
            step = distance(self.last_odom_xy[0], self.last_odom_xy[1], p.x, p.y)
            if step < 1.0:                       # ignore teleports / resets
                self.odometer += step
        self.last_odom_xy = (p.x, p.y)

    def _on_amcl(self, msg: PoseWithCovarianceStamped):
        c = msg.pose.covariance
        self.cov = math.sqrt(max(0.0, c[0] + c[7]))

    def _publish(self):
        s = RobotStatus()
        s.header.stamp = self.get_clock().now().to_msg()
        s.header.frame_id = "map"
        try:
            t = self.tf.lookup_transform("map", "base_footprint", rclpy.time.Time())
            s.x, s.y = t.transform.translation.x, t.transform.translation.y
            q = t.transform.rotation
            s.yaw = yaw_from_quaternion(q.x, q.y, q.z, q.w)
            s.localized = True
            self._extend_trail(s.x, s.y, s.yaw)
        except TransformException:
            s.localized = False
        s.localization_error = float(self.cov) if self.cov is not None else -1.0
        if self.odom:
            s.linear_velocity = float(self.odom.twist.twist.linear.x)
            s.angular_velocity = float(self.odom.twist.twist.angular.z)
        s.commanded_linear = float(self.cmd.linear.x)
        s.commanded_angular = float(self.cmd.angular.z)
        s.odometer = float(self.odometer)
        if self.battery:
            b = self.battery
            s.battery_percent = float(b.percentage * 100.0)
            s.battery_voltage = float(b.voltage)
            s.battery_current = float(-b.current)
            s.power = float(b.voltage * -b.current)
            s.charging = b.power_supply_status in (BatteryState.POWER_SUPPLY_STATUS_CHARGING,
                                                   BatteryState.POWER_SUPPLY_STATUS_FULL)
        if self.mission:
            m = self.mission
            s.mode, s.mode_name = m.mode, m.mode_name
            s.task_id = m.task.task_id
            s.target_station = m.target_station
            s.task_progress = m.task_progress
            s.distance_remaining = m.distance_remaining
            s.deliveries_completed = m.deliveries_completed
            s.deliveries_failed = m.deliveries_failed
        if self.safety:
            sf = self.safety
            s.safety_level = sf.level
            s.safety_reason = sf.reason
            s.speed_limit = sf.speed_limit
            s.min_obstacle_distance = sf.min_obstacle_distance
        self.pub.publish(s)

    def _extend_trail(self, x, y, yaw):
        poses = self.trail.poses
        if poses:
            last = poses[-1].pose.position
            if distance(last.x, last.y, x, y) < self.trail_spacing:
                return
        ps = PoseStamped()
        ps.header.frame_id = "map"
        ps.header.stamp = self.get_clock().now().to_msg()
        ps.pose.position.x, ps.pose.position.y = x, y
        ps.pose.orientation.z, ps.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        poses.append(ps)
        if len(poses) > self.trail_max:
            del poses[: len(poses) - self.trail_max]
        self.trail.header.stamp = ps.header.stamp


def main(args=None):
    rclpy.init(args=args)
    node = TelemetryManager()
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
