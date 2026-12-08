"""world_controller: the parts of the warehouse that move on their own.

* automatic sliding doors open when a vehicle approaches (JointPositionController)
* a forklift patrols the dispatch hall and yields to the robot (DiffDrive)
* /aurora/sim/inject_fault - fault injection used by the demo scenarios:
    obstacle       pallet cart placed on the robot's planned path
    lidar_dropout  the lidar driver process is killed (launch respawns it)
    battery_drain  battery_manager.drain_multiplier = value
    forklift       enable / disable forklift traffic
* /aurora/sim/state (std_msgs/String, JSON) for the dashboard
"""
import json
import math
import shutil
import subprocess
import threading

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry, Path
from rcl_interfaces.msg import Parameter, ParameterType, ParameterValue
from rcl_interfaces.srv import SetParameters
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import Float64, String
from tf2_ros import Buffer, TransformException, TransformListener

from aurora_interfaces.srv import InjectFault

try:
    from ros_gz_interfaces.srv import SetEntityPose
except ImportError:
    SetEntityPose = None


def _yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def _wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


class WorldController(Node):
    def __init__(self):
        super().__init__("world_controller")
        self.cb = ReentrantCallbackGroup()
        p = lambda n, d: self.declare_parameter(n, d).value  # noqa: E731
        self.world = p("world_name", "warehouse")
        names = p("doors.names", ["door_d1", "door_d2"])
        self.doors = {}
        for n in names:
            xy = p(f"doors.{n}.position", [7.5, 0.0])
            self.doors[n] = {"x": xy[0], "y": xy[1], "open": False, "cmd": 0.0,
                             "pub": self.create_publisher(Float64, f"/aurora/{n}/cmd", 10)}
        self.door_open_pos = p("doors.open_position", 0.98)
        self.robot_radius = p("doors.robot_trigger_radius", 5.0)
        self.forklift_radius = p("doors.forklift_trigger_radius", 3.2)
        self.door_hold = p("doors.hold_time", 3.0)
        self.fl_start = p("forklift.start", [9.6, -8.6, math.pi / 2])
        route = p("forklift.route", [9.6, -8.6, 9.6, 5.0])
        self.fl_route = [(route[i], route[i + 1]) for i in range(0, len(route), 2)]
        self.fl_speed = p("forklift.speed", 0.6)
        self.fl_dwell = p("forklift.dwell", 6.0)
        self.fl_yield = p("forklift.yield_distance", 3.0)
        self.fl_enabled = p("forklift.enabled", True)
        self.cart_park = p("obstacle.park", [22.0, 12.0])
        self.cart_ahead = p("obstacle.distance_ahead", 2.4)
        self.lidar_node = p("lidar_bridge_node", "lidar_bridge")

        self.robot = None
        self.forklift = None
        self.fl_target = 1
        self.fl_wait_until = 0.0
        self.fl_state = "driving"
        self.plan = []
        self.cart = {"active": False, "x": self.cart_park[0], "y": self.cart_park[1]}
        self.faults = {"lidar_dropout": False, "battery_drain": 1.0}
        self.door_last_trigger = {n: -1e9 for n in self.doors}

        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        self.fl_cmd = self.create_publisher(Twist, "/model/forklift/cmd_vel", 10)
        self.state_pub = self.create_publisher(String, "/aurora/sim/state", 10)
        self.create_subscription(Odometry, "/model/forklift/odometry", self._on_forklift, 10, callback_group=self.cb)
        self.create_subscription(Path, "/plan", self._on_plan, 10, callback_group=self.cb)
        self.create_service(InjectFault, "/aurora/sim/inject_fault", self._srv_fault, callback_group=self.cb)
        self.set_pose_cli = None
        if SetEntityPose is not None:
            self.set_pose_cli = self.create_client(SetEntityPose, f"/world/{self.world}/set_pose", callback_group=self.cb)
        self.param_cli = self.create_client(SetParameters, "/battery_manager/set_parameters", callback_group=self.cb)
        self.create_timer(0.1, self._tick, callback_group=self.cb)
        self.create_timer(0.2, self._publish_state, callback_group=self.cb)

    def _now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    # ----------------------------------------------------------------- inputs
    def _on_forklift(self, msg: Odometry):
        # DiffDrive odometry starts at the spawn pose: compose with the start pose
        sx, sy, syaw = self.fl_start
        ox, oy = msg.pose.pose.position.x, msg.pose.pose.position.y
        c, s = math.cos(syaw), math.sin(syaw)
        self.forklift = (sx + c * ox - s * oy, sy + s * ox + c * oy, _wrap(syaw + _yaw(msg.pose.pose.orientation)))

    def _on_plan(self, msg: Path):
        self.plan = [(p.pose.position.x, p.pose.position.y) for p in msg.poses]

    def _update_robot(self):
        try:
            t = self.tf.lookup_transform("map", "base_footprint", rclpy.time.Time())
            self.robot = (t.transform.translation.x, t.transform.translation.y, _yaw(t.transform.rotation))
        except TransformException:
            pass

    # ------------------------------------------------------------------ loop
    def _tick(self):
        now = self._now()
        if now <= 0:
            return
        self._update_robot()
        self._doors(now)
        self._drive_forklift(now)

    def _doors(self, now):
        for name, d in self.doors.items():
            near = False
            if self.robot and math.hypot(self.robot[0] - d["x"], self.robot[1] - d["y"]) < self.robot_radius:
                near = True
            if self.forklift and math.hypot(self.forklift[0] - d["x"], self.forklift[1] - d["y"]) < self.forklift_radius:
                near = True
            if near:
                self.door_last_trigger[name] = now
            want_open = now - self.door_last_trigger[name] < self.door_hold
            d["open"] = want_open
            d["cmd"] = self.door_open_pos if want_open else 0.0
            d["pub"].publish(Float64(data=d["cmd"]))

    def _drive_forklift(self, now):
        cmd = Twist()
        if not self.fl_enabled or self.forklift is None:
            self.fl_state = "parked" if not self.fl_enabled else "waiting"
            self.fl_cmd.publish(cmd)
            return
        x, y, yaw = self.forklift
        if self.robot is not None:
            dx, dy = self.robot[0] - x, self.robot[1] - y
            ahead = dx * math.cos(yaw) + dy * math.sin(yaw)
            if math.hypot(dx, dy) < self.fl_yield and ahead > -0.5:
                self.fl_state = "yielding"
                self.fl_cmd.publish(cmd)
                return
        if now < self.fl_wait_until:
            self.fl_state = "loading"
            self.fl_cmd.publish(cmd)
            return
        tx, ty = self.fl_route[self.fl_target]
        dist = math.hypot(tx - x, ty - y)
        if dist < 0.25:
            self.fl_target = (self.fl_target + 1) % len(self.fl_route)
            self.fl_wait_until = now + self.fl_dwell
            self.fl_cmd.publish(cmd)
            return
        err = _wrap(math.atan2(ty - y, tx - x) - yaw)
        self.fl_state = "driving"
        if abs(err) > 0.35:
            cmd.angular.z = 0.5 * math.copysign(1.0, err)
        else:
            cmd.linear.x = min(self.fl_speed, 0.4 * dist + 0.1)
            cmd.angular.z = 1.2 * err
        self.fl_cmd.publish(cmd)

    # ---------------------------------------------------------- fault injection
    def _srv_fault(self, req, resp):
        f = req.fault
        if f == "obstacle":
            ok, msg = self._place_cart(req.active)
        elif f == "lidar_dropout":
            ok, msg = self._lidar_dropout()
        elif f == "battery_drain":
            ok, msg = self._battery_drain(req.value if req.active else 1.0)
        elif f == "forklift":
            self.fl_enabled = bool(req.active)
            ok, msg = True, f"forklift traffic {'on' if self.fl_enabled else 'off'}"
        else:
            ok, msg = False, f"unknown fault '{f}'"
        level = self.get_logger().warn if ok else self.get_logger().error
        level(f"inject_fault {f} active={req.active}: {msg}")
        resp.success, resp.message = ok, msg
        return resp

    def _place_cart(self, active):
        if not active:
            x, y, yaw = self.cart_park[0], self.cart_park[1], 0.0
        else:
            if self.robot is None or len(self.plan) < 2:
                return False, "robot has no active plan"
            x, y, yaw = self._point_ahead_on_plan(self.cart_ahead)
            if x is None:
                return False, "plan too short for an obstacle"
            yaw += math.pi / 2       # cart placed across the path
        ok, msg = self._set_pose("pallet_cart", x, y, 0.02, yaw)
        if ok:
            self.cart = {"active": active, "x": round(x, 2), "y": round(y, 2)}
        return ok, msg if not ok else (f"pallet cart at ({x:.1f}, {y:.1f})" if active else "pallet cart removed")

    def _point_ahead_on_plan(self, ahead):
        rx, ry = self.robot[0], self.robot[1]
        start = min(range(len(self.plan)), key=lambda i: math.hypot(self.plan[i][0] - rx, self.plan[i][1] - ry))
        travelled = 0.0
        for i in range(start, len(self.plan) - 1):
            (ax, ay), (bx, by) = self.plan[i], self.plan[i + 1]
            seg = math.hypot(bx - ax, by - ay)
            if travelled + seg >= ahead:
                t = (ahead - travelled) / seg if seg > 0 else 0.0
                return ax + t * (bx - ax), ay + t * (by - ay), math.atan2(by - ay, bx - ax)
            travelled += seg
        return None, None, None

    def _set_pose(self, name, x, y, z, yaw):
        if self.set_pose_cli is not None and self.set_pose_cli.wait_for_service(timeout_sec=0.5):
            req = SetEntityPose.Request()
            req.entity.name = name
            req.pose.position.x, req.pose.position.y, req.pose.position.z = x, y, z
            req.pose.orientation.z, req.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
            done = threading.Event()
            fut = self.set_pose_cli.call_async(req)
            fut.add_done_callback(lambda _f: done.set())
            if done.wait(3.0) and fut.result() is not None and fut.result().success:
                return True, "ok"
        gz = shutil.which("gz")
        if gz is None:
            return False, "neither the set_pose bridge nor the gz CLI is available"
        req = (f'name: "{name}", position: {{x: {x:.3f}, y: {y:.3f}, z: {z:.3f}}}, '
               f'orientation: {{x: 0, y: 0, z: {math.sin(yaw / 2):.5f}, w: {math.cos(yaw / 2):.5f}}}')
        try:
            out = subprocess.run([gz, "service", "-s", f"/world/{self.world}/set_pose", "--reqtype", "gz.msgs.Pose",
                                  "--reptype", "gz.msgs.Boolean", "--timeout", "3000", "--req", req],
                                 capture_output=True, text=True, timeout=6)
        except subprocess.TimeoutExpired:
            return False, "gz service timed out"
        return ("true" in out.stdout), out.stdout.strip() or out.stderr.strip()

    def _lidar_dropout(self):
        pkill = shutil.which("pkill")
        if pkill is None:
            return False, "pkill not available"
        res = subprocess.run([pkill, "-f", f"__node:={self.lidar_node}"], capture_output=True)
        if res.returncode != 0:
            return False, "lidar driver process not found"
        self.faults["lidar_dropout"] = True
        threading.Timer(15.0, lambda: self.faults.__setitem__("lidar_dropout", False)).start()
        return True, "lidar driver killed - the launch supervisor restarts it"

    def _battery_drain(self, value):
        if not self.param_cli.wait_for_service(timeout_sec=1.0):
            return False, "battery_manager parameter service not available"
        prm = Parameter(name="drain_multiplier",
                        value=ParameterValue(type=ParameterType.PARAMETER_DOUBLE, double_value=float(value)))
        done = threading.Event()
        fut = self.param_cli.call_async(SetParameters.Request(parameters=[prm]))
        fut.add_done_callback(lambda _f: done.set())
        if not done.wait(3.0):
            return False, "timeout"
        self.faults["battery_drain"] = float(value)
        return True, f"battery drain x{value:.1f}"

    # ------------------------------------------------------------------ output
    def _publish_state(self):
        state = {
            "doors": {n: {"x": d["x"], "y": d["y"], "open": d["open"]} for n, d in self.doors.items()},
            "forklift": {"x": round(self.forklift[0], 2), "y": round(self.forklift[1], 2),
                         "yaw": round(self.forklift[2], 2), "state": self.fl_state,
                         "enabled": self.fl_enabled} if self.forklift else None,
            "cart": self.cart,
            "faults": self.faults,
        }
        self.state_pub.publish(String(data=json.dumps(state)))

    def stop(self):
        self.fl_cmd.publish(Twist())


def main(args=None):
    rclpy.init(args=args)
    node = WorldController()
    ex = MultiThreadedExecutor(num_threads=3)
    ex.add_node(node)
    try:
        ex.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        try:
            node.stop()
        except Exception:
            pass
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
