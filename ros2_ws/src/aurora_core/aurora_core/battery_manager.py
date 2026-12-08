"""Battery manager: energy model driven by the measured motion of the robot.

Publishes sensor_msgs/BatteryState on /aurora/battery. The robot charges when it
stands still on the inductive pad of the dock (pose from TF map->base_footprint).
Parameters drain_multiplier / energy_scale can be changed at run time.
"""
import rclpy
from nav_msgs.msg import Odometry
from rcl_interfaces.msg import SetParametersResult
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState
from tf2_ros import Buffer, TransformException, TransformListener

from aurora_core.events import EventLog
from aurora_core.logic.battery_model import BatteryModel, BatteryParams
from aurora_core.logic.geometry import distance


class BatteryManager(Node):
    def __init__(self):
        super().__init__("battery_manager")
        p = lambda n, d: self.declare_parameter(n, d).value  # noqa: E731
        params = BatteryParams(
            capacity_ah=p("capacity_ah", 40.0), cells_series=int(p("cells_series", 13)),
            internal_resistance=p("internal_resistance", 0.06), base_power=p("base_power", 46.0),
            rolling_power=p("rolling_power", 78.0), accel_power=p("accel_power", 55.0),
            turn_power=p("turn_power", 22.0), charge_current=p("charge_current", 32.0),
            taper_soc=p("taper_soc", 0.85), energy_scale=p("energy_scale", 40.0),
            drain_multiplier=p("drain_multiplier", 1.0))
        self.model = BatteryModel(params, soc=p("initial_percent", 100.0) / 100.0)
        home = p("home_station", "HOME_DOCK")
        self.dock = self.declare_parameter(f"stations.{home}.pose", [-13.8, -7.5, 3.1416]).value
        self.pad_radius = p("pad_radius", 0.3)
        self.rate = p("publish_rate", 2.0)
        self.events = EventLog(self, "battery_manager")
        self.add_on_set_parameters_callback(self._on_params)

        self.v = self.w = self.prev_v = 0.0
        self.accel = 0.0
        self.last_odom_t = None
        self.last_step = None
        self.charging = False
        self.warned = set()
        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        self.pub = self.create_publisher(BatteryState, "/aurora/battery", 10)
        self.create_subscription(Odometry, "/odom", self._on_odom, qos_profile_sensor_data)
        self.create_timer(0.1, self._step)
        self.create_timer(1.0 / self.rate, self._publish)

    def _on_params(self, params):
        for prm in params:
            if prm.name == "drain_multiplier":
                self.model.p.drain_multiplier = max(0.0, float(prm.value))
                self.events.warn("BATTERY_LOAD", f"drain multiplier set to {prm.value:.1f}x")
            elif prm.name == "energy_scale":
                self.model.p.energy_scale = max(0.0, float(prm.value))
        return SetParametersResult(successful=True)

    def _on_odom(self, msg: Odometry):
        t = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        self.v = msg.twist.twist.linear.x
        self.w = msg.twist.twist.angular.z
        if self.last_odom_t is not None and t > self.last_odom_t:
            a = (self.v - self.prev_v) / (t - self.last_odom_t)
            self.accel = 0.8 * self.accel + 0.2 * a
        self.prev_v, self.last_odom_t = self.v, t

    def _on_pad(self):
        try:
            tr = self.tf.lookup_transform("map", "base_footprint", rclpy.time.Time())
        except TransformException:
            return False
        d = distance(tr.transform.translation.x, tr.transform.translation.y, self.dock[0], self.dock[1])
        return d < self.pad_radius and abs(self.v) < 0.03 and abs(self.w) < 0.05

    def _step(self):
        now = self.get_clock().now().nanoseconds * 1e-9
        if self.last_step is None or now <= self.last_step:
            self.last_step = now
            return
        dt = min(0.5, now - self.last_step)
        self.last_step = now
        charging = self._on_pad()
        if charging != self.charging:
            self.charging = charging
            if charging:
                self.events.info("CHARGING", f"charging contact established at {self.model.percent:.0f}%")
            else:
                self.events.info("UNDOCKED", f"left the charger at {self.model.percent:.0f}%")
        power = self.model.power_demand(self.v, self.w, self.accel)
        self.model.step(dt, power, charging)
        pct = self.model.percent
        for threshold in (50, 20, 10):
            if pct < threshold and threshold not in self.warned:
                self.warned.add(threshold)
                (self.events.warn if threshold > 10 else self.events.error)(
                    "BATTERY_LEVEL", f"battery below {threshold}%")
            elif pct > threshold + 5:
                self.warned.discard(threshold)

    def _publish(self):
        m = self.model
        msg = BatteryState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "base_link"
        msg.voltage = float(m.voltage)
        msg.current = float(-m.current)            # REP: negative while discharging
        msg.charge = float(m.soc * m.p.capacity_ah)
        msg.capacity = float(m.p.capacity_ah)
        msg.design_capacity = float(m.p.capacity_ah)
        msg.percentage = float(m.soc)
        msg.temperature = float(24.0 + 0.04 * abs(m.current) ** 1.5)
        if self.charging:
            msg.power_supply_status = (BatteryState.POWER_SUPPLY_STATUS_FULL if m.soc >= 0.999
                                       else BatteryState.POWER_SUPPLY_STATUS_CHARGING)
        else:
            msg.power_supply_status = BatteryState.POWER_SUPPLY_STATUS_DISCHARGING
        msg.power_supply_health = BatteryState.POWER_SUPPLY_HEALTH_GOOD
        msg.power_supply_technology = BatteryState.POWER_SUPPLY_TECHNOLOGY_LION
        msg.present = True
        msg.location = "chassis"
        msg.serial_number = "AUR01-BAT-13S40"
        self.pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = BatteryManager()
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
