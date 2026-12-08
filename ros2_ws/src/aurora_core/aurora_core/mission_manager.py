"""Mission manager: owns the delivery queue and drives Nav2.

Interfaces
  action  /aurora/delivery           aurora_interfaces/action/Delivery   (server)
  service /aurora/set_destination    aurora_interfaces/srv/SetDestination
  service /aurora/mission/command    aurora_interfaces/srv/MissionCommand
  topic   /aurora/mission/state      aurora_interfaces/msg/MissionState  (pub, latched)
  topic   /aurora/events             aurora_interfaces/msg/MissionEvent  (pub, latched history)
  topic   /aurora/markers            visualization_msgs/MarkerArray      (pub, latched)
  topic   /aurora/safety/state, /aurora/battery                           (sub)
  action  navigate_to_pose, compute_path_to_pose                          (Nav2 clients)
"""
import math
import threading
import time

import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import ComputePathToPose, NavigateToPose
from rclpy.action import ActionClient, ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import BatteryState
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import Marker, MarkerArray

from aurora_interfaces.action import Delivery
from aurora_interfaces.msg import DeliveryTask, MissionEvent, MissionState, SafetyState
from aurora_interfaces.srv import MissionCommand, SetDestination
from aurora_core.events import EventLog
from aurora_core.logic.geometry import distance, quaternion_from_yaw, yaw_from_quaternion
from aurora_core.logic.mission_logic import (BatteryPolicy, Mode, Task, TaskIdFactory, TaskQueue,
                                             TaskState, leg_fraction, task_progress, validate_stops)

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                     reliability=ReliabilityPolicy.RELIABLE)


class Leg:
    """One navigation goal (task stop, return to dock)."""

    def __init__(self, seq, target, pose, purpose):
        self.seq = seq
        self.target = target
        self.pose = pose
        self.purpose = purpose        # task | home
        self.phase = "planning"       # planning | driving
        self.handle = None
        self.initial_distance = 0.0
        self.remaining = 0.0
        self.eta = 0.0
        self.recoveries = 0
        self.retries = 0


class MissionManager(Node):
    def __init__(self):
        super().__init__("mission_manager")
        self.cb = ReentrantCallbackGroup()
        self.lock = threading.RLock()

        p = self.declare_parameter
        self.home_station = p("home_station", "HOME_DOCK").value
        self.dock_tolerance = p("dock_tolerance", 0.35).value
        self.dwell_time = p("dwell_time", 3.0).value
        self.max_leg_retries = p("max_leg_retries", 1).value
        self.auto_resume_after_fault = p("auto_resume_after_fault", False).value
        self.require_safety = p("require_safety_monitor", True).value
        self.precheck_paths = p("precheck_paths", True).value
        self.policy = BatteryPolicy(low=p("battery.low", 20.0).value,
                                    critical=p("battery.critical", 8.0).value,
                                    resume=p("battery.resume", 80.0).value,
                                    min_to_start=p("battery.min_to_start", 30.0).value)
        self.stations = self._load_stations()

        self.events = EventLog(self, "mission_manager")
        self.queue = TaskQueue()
        self.new_id = TaskIdFactory("T")
        self.mode = Mode.IDLE
        self.message = "ready"
        self.task = None
        self.leg = None
        self.leg_seq = 0
        self.dwell_until = None
        self.resume_target = None          # Mode to return to after PAUSED
        self.charge_requested = False
        self.completed = 0
        self.failed = 0
        self.pose = None
        self.safety = None
        self.safety_stamp = 0.0
        self.battery_pct = 100.0
        self.charging = False
        self.handles = {}                   # task_id -> goal handle

        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        self.nav = ActionClient(self, NavigateToPose, "navigate_to_pose", callback_group=self.cb)
        self.planner = ActionClient(self, ComputePathToPose, "compute_path_to_pose", callback_group=self.cb)

        self.state_pub = self.create_publisher(MissionState, "/aurora/mission/state", LATCHED)
        self.marker_pub = self.create_publisher(MarkerArray, "/aurora/markers", LATCHED)
        self.create_subscription(SafetyState, "/aurora/safety/state", self._on_safety, 10, callback_group=self.cb)
        self.create_subscription(BatteryState, "/aurora/battery", self._on_battery, 10, callback_group=self.cb)
        self.create_service(SetDestination, "/aurora/set_destination", self._srv_set_destination, callback_group=self.cb)
        self.create_service(MissionCommand, "/aurora/mission/command", self._srv_command, callback_group=self.cb)
        self.delivery_server = ActionServer(
            self, Delivery, "/aurora/delivery", execute_callback=self._execute_delivery,
            goal_callback=self._goal_delivery, cancel_callback=lambda _: CancelResponse.ACCEPT,
            callback_group=self.cb)

        self.create_timer(0.2, self._tick, callback_group=self.cb)
        self.create_timer(5.0, self._publish_markers, callback_group=self.cb)
        self._publish_markers()
        self.events.info("MISSION_READY", f"{len(self.stations)} stations loaded, waiting for orders")

    # ------------------------------------------------------------------ setup
    def _load_stations(self):
        names = self.declare_parameter("stations.names", [""]).value
        out = {}
        for name in names:
            if not name:
                continue
            pose = self.declare_parameter(f"stations.{name}.pose", [0.0, 0.0, 0.0]).value
            kind = self.declare_parameter(f"stations.{name}.kind", "pickup").value
            label = self.declare_parameter(f"stations.{name}.label", name).value
            out[name] = {"pose": tuple(float(v) for v in pose), "kind": kind, "label": label}
        if self.home_station not in out:
            self.get_logger().warn(f"home station {self.home_station} is not defined")
        return out

    # -------------------------------------------------------------- callbacks
    def _on_safety(self, msg: SafetyState):
        self.safety = msg
        self.safety_stamp = time.monotonic()

    def _on_battery(self, msg: BatteryState):
        self.battery_pct = msg.percentage * 100.0 if msg.percentage <= 1.0 else msg.percentage
        self.charging = msg.power_supply_status == BatteryState.POWER_SUPPLY_STATUS_CHARGING

    def _update_pose(self):
        try:
            t = self.tf.lookup_transform("map", "base_footprint", rclpy.time.Time())
        except TransformException:
            return
        q = t.transform.rotation
        self.pose = (t.transform.translation.x, t.transform.translation.y,
                     yaw_from_quaternion(q.x, q.y, q.z, q.w))

    def _at_dock(self):
        home = self.stations.get(self.home_station)
        if not home or not self.pose:
            return False
        return distance(self.pose[0], self.pose[1], *home["pose"][:2]) < self.dock_tolerance

    # ------------------------------------------------------------ main loop
    def _tick(self):
        with self.lock:
            self._update_pose()
            self._apply_safety()
            self._apply_battery()
            self._schedule()
            self._publish_state()

    def _safety_level(self):
        if self.safety is None or time.monotonic() - self.safety_stamp > 2.0:
            return None
        return self.safety.level

    def _apply_safety(self):
        level = self._safety_level()
        if level == SafetyState.LEVEL_EMERGENCY_STOP and self.mode != Mode.EMERGENCY_STOP:
            self._interrupt(Mode.EMERGENCY_STOP)
            self.events.error("ESTOP", f"emergency stop: {self.safety.reason}")
        elif level == SafetyState.LEVEL_SENSOR_FAULT and self.mode not in (Mode.SAFE_STOP, Mode.EMERGENCY_STOP):
            self._interrupt(Mode.SAFE_STOP)
            self.events.error("SAFE_STOP", f"safe stop - {self.safety.reason}")
        elif level is not None and level < SafetyState.LEVEL_SENSOR_FAULT and \
                self.mode in (Mode.EMERGENCY_STOP, Mode.SAFE_STOP):
            if self.mode == Mode.SAFE_STOP and self.auto_resume_after_fault:
                self.events.info("FAULT_CLEARED", "sensors back online, resuming")
                self._resume()
            else:
                was = self.mode.name
                self.mode = Mode.PAUSED
                self.message = "safety restored - press RESUME to continue"
                self.events.warn("SAFETY_RESTORED", f"{was} cleared, motion stays locked until RESUME")

    def _apply_battery(self):
        pct = self.battery_pct
        if self.policy.needs_charge(pct, self.charging) and not self.charge_requested and \
                self.mode in (Mode.IDLE, Mode.NAVIGATING) and not self._at_dock():
            self.charge_requested = True
            self.events.warn("LOW_BATTERY", f"battery {pct:.0f}% below {self.policy.low:.0f}%, returning to charge")
            if self.task is not None:
                self._cancel_leg()
                self.task.state = TaskState.QUEUED
                self.queue.push(self.task, front=True)
                self.events.info("TASK_DEFERRED", f"{self.task.task_id} resumes after charging")
                self.task = None
                self.dwell_until = None
            self._go_home()
        if self.mode == Mode.CHARGING:
            if not self.charging and not self._at_dock():
                self.mode = Mode.IDLE
            elif self.charge_requested and self.policy.charged(pct):
                self.charge_requested = False
                self.mode = Mode.IDLE
                self.events.info("CHARGED", f"battery {pct:.0f}%, back in service")
            elif not self.charge_requested and len(self.queue) and self.policy.can_start(pct):
                self.mode = Mode.IDLE

    def _schedule(self):
        now = self._now()
        if self.dwell_until is not None and now >= self.dwell_until and self.mode == Mode.NAVIGATING:
            self.dwell_until = None
            self._next_stop()
        if self.mode != Mode.IDLE or self.task is not None:
            return
        if self.require_safety and self._safety_level() is None:
            self.message = "waiting for safety monitor"
            return
        if len(self.queue) == 0:
            if self._at_dock() and self.charging and self.battery_pct < 99.0:
                self.mode = Mode.CHARGING
                self.message = "charging on dock"
            else:
                self.message = "idle, waiting for orders"
            return
        if not self.policy.can_start(self.battery_pct):
            if self._at_dock():
                self.mode, self.message = Mode.CHARGING, "charging before next task"
                self.charge_requested = True
            elif not self.charge_requested:
                self.charge_requested = True
                self.events.warn("LOW_BATTERY", "not enough charge to start the next task")
                self._go_home()
            return
        self.task = self.queue.pop()
        self.task.state = TaskState.ACTIVE
        self.task.started = now
        self.mode = Mode.NAVIGATING
        self.events.info("TASK_STARTED", f"{self.task.task_id}: {' -> '.join(self.task.stops)}")
        self._start_leg(self.task.current_stop, "task")

    # ---------------------------------------------------------------- legs
    def _start_leg(self, target, purpose):
        station = self.stations[target]
        self.leg_seq += 1
        leg = Leg(self.leg_seq, target, station["pose"], purpose)
        self.leg = leg
        self.message = f"planning route to {target}"
        if self.precheck_paths:
            if not self.planner.wait_for_server(timeout_sec=0.5):
                self.events.warn("PLANNER_WAIT", "planner not ready yet, sending goal directly")
                self._send_nav(leg)
                return
            goal = ComputePathToPose.Goal()
            goal.goal = self._pose_stamped(leg.pose)
            goal.use_start = False
            fut = self.planner.send_goal_async(goal)
            fut.add_done_callback(lambda f, s=leg.seq: self._on_plan_accepted(f, s))
        else:
            self._send_nav(leg)

    def _on_plan_accepted(self, fut, seq):
        handle = fut.result()
        if not handle.accepted:
            with self.lock:
                if self.leg and self.leg.seq == seq:
                    self._leg_failed("PLANNER_REJECTED", "planner rejected the request")
            return
        handle.get_result_async().add_done_callback(lambda f, s=seq: self._on_plan_result(f, s))

    def _on_plan_result(self, fut, seq):
        res = fut.result()
        with self.lock:
            leg = self.leg
            if not leg or leg.seq != seq:
                return
            path = res.result.path if res else None
            if res is None or res.status != GoalStatus.STATUS_SUCCEEDED or path is None or len(path.poses) < 2:
                err = getattr(res.result, "error_msg", "") if res else ""
                self._leg_failed("UNREACHABLE", f"no path to {leg.target}" + (f" ({err})" if err else ""))
                return
            pts = [(ps.pose.position.x, ps.pose.position.y) for ps in path.poses]
            leg.initial_distance = sum(distance(*a, *b) for a, b in zip(pts[:-1], pts[1:]))
            leg.remaining = leg.initial_distance
            self._send_nav(leg)

    def _send_nav(self, leg):
        if not self.nav.wait_for_server(timeout_sec=2.0):
            self._leg_failed("NAV2_UNAVAILABLE", "navigate_to_pose server not available")
            return
        goal = NavigateToPose.Goal()
        goal.pose = self._pose_stamped(leg.pose)
        leg.phase = "driving"
        self.message = f"driving to {leg.target}"
        fut = self.nav.send_goal_async(goal, feedback_callback=lambda fb, s=leg.seq: self._on_nav_feedback(fb, s))
        fut.add_done_callback(lambda f, s=leg.seq: self._on_nav_accepted(f, s))

    def _on_nav_accepted(self, fut, seq):
        handle = fut.result()
        with self.lock:
            if not self.leg or self.leg.seq != seq:
                if handle.accepted:
                    handle.cancel_goal_async()
                return
            if not handle.accepted:
                self._leg_failed("NAV_REJECTED", "Nav2 rejected the goal")
                return
            self.leg.handle = handle
        handle.get_result_async().add_done_callback(lambda f, s=seq: self._on_nav_result(f, s))

    def _on_nav_feedback(self, fb, seq):
        with self.lock:
            if self.leg and self.leg.seq == seq:
                f = fb.feedback
                self.leg.remaining = f.distance_remaining
                if self.leg.initial_distance <= 0.0:
                    self.leg.initial_distance = f.distance_remaining
                self.leg.eta = f.estimated_time_remaining.sec + f.estimated_time_remaining.nanosec * 1e-9
                if f.number_of_recoveries > self.leg.recoveries:
                    self.events.warn("RECOVERY", f"Nav2 recovery #{f.number_of_recoveries} towards {self.leg.target}")
                self.leg.recoveries = f.number_of_recoveries

    def _on_nav_result(self, fut, seq):
        res = fut.result()
        with self.lock:
            leg = self.leg
            if not leg or leg.seq != seq:
                return
            if res.status == GoalStatus.STATUS_SUCCEEDED:
                self._leg_succeeded()
            elif res.status == GoalStatus.STATUS_CANCELED:
                return
            else:
                code = getattr(res.result, "error_code", 0)
                msg = getattr(res.result, "error_msg", "")
                if leg.retries < self.max_leg_retries:
                    leg.retries += 1
                    self.events.warn("RETRY", f"navigation to {leg.target} failed (code {code}), retrying")
                    self._send_nav(leg)
                else:
                    self._leg_failed("NAV_FAILED", f"navigation to {leg.target} failed (code {code}) {msg}".strip())

    def _cancel_leg(self):
        leg, self.leg = self.leg, None
        if leg and leg.handle:
            leg.handle.cancel_goal_async()

    def _leg_succeeded(self):
        leg, self.leg = self.leg, None
        if leg.purpose == "home":
            self.events.info("DOCKED", "arrived at the charging dock")
            if self.charge_requested or self.battery_pct < self.policy.resume:
                self.mode, self.message = Mode.CHARGING, "charging"
                self.charge_requested = True
            else:
                self.mode, self.message = Mode.IDLE, "parked on dock"
            return
        task = self.task
        task.distance += leg.initial_distance
        self.events.info("ARRIVED", f"{task.task_id} reached {leg.target} ({task.stop_index + 1}/{len(task.stops)})")
        task.stop_index += 1
        self.dwell_until = self._now() + self.dwell_time
        kind = self.stations[leg.target]["kind"]
        self.message = ("unloading" if kind == "dropoff" else "loading") + f" at {leg.target}"

    def _next_stop(self):
        task = self.task
        if task is None:
            return
        if not task.done:
            self._start_leg(task.current_stop, "task")
            return
        task.state = TaskState.SUCCEEDED
        self.completed += 1
        dur = self._now() - task.started
        self.events.info("TASK_DONE", f"{task.task_id} delivered in {dur:.0f} s, {task.distance:.1f} m")
        self.task = None
        if task.return_home:
            self._go_home()
        else:
            self.mode, self.message = Mode.IDLE, "task complete"

    def _leg_failed(self, code, message):
        leg, self.leg = self.leg, None
        self.events.error(code, message)
        if leg and leg.purpose == "task" and self.task is not None:
            self.task.state = TaskState.FAILED
            self.task.error_code, self.task.message = code, message
            self.failed += 1
            self.task = None
        self.dwell_until = None
        self.mode, self.message = Mode.IDLE, f"{code}: {message}"

    def _go_home(self):
        if self.home_station not in self.stations:
            return
        if self._at_dock():
            self.mode = Mode.CHARGING if self.charge_requested else Mode.IDLE
            return
        self.mode = Mode.RETURNING
        self._start_leg(self.home_station, "home")

    def _interrupt(self, new_mode):
        if self.mode in (Mode.NAVIGATING, Mode.RETURNING):
            self.resume_target = self.mode
        self._cancel_leg()
        self.dwell_until = None
        self.mode = new_mode
        self.message = new_mode.name.replace("_", " ").lower()

    def _resume(self):
        target = self.resume_target
        self.resume_target = None
        if self.task is not None:
            self.mode = Mode.NAVIGATING
            if self.task.done:
                self._next_stop()
            else:
                self._start_leg(self.task.current_stop, "task")
        elif target == Mode.RETURNING:
            self._go_home()
        else:
            self.mode = Mode.IDLE
        self.events.info("RESUMED", "motion resumed by operator")

    # -------------------------------------------------------------- services
    def _enqueue(self, stops, return_home, priority, source, task_id=""):
        ok, why = validate_stops(stops, self.stations)
        if not ok:
            return None, why
        task = Task(task_id or self.new_id(), list(stops), return_home, priority, source, created=self._now())
        self.queue.push(task)
        self.events.info("TASK_ACCEPTED", f"{task.task_id} queued: {' -> '.join(stops)} (from {source})")
        return task, "queued"

    def _srv_set_destination(self, req, resp):
        with self.lock:
            if req.use_pose:
                name = f"POSE_{req.x:+.1f}_{req.y:+.1f}"
                self.stations[name] = {"pose": (req.x, req.y, req.yaw), "kind": "waypoint", "label": name}
                stops = [name]
            else:
                stops = [req.station]
            task, why = self._enqueue(stops, False, 0, "set_destination")
            resp.accepted = task is not None
            resp.task_id = task.task_id if task else ""
            resp.message = why
        return resp

    def _srv_command(self, req, resp):
        with self.lock:
            c = req.command
            level = self._safety_level()
            if c == MissionCommand.Request.PAUSE:
                if self.mode in (Mode.NAVIGATING, Mode.RETURNING):
                    self._interrupt(Mode.PAUSED)
                    self.events.info("PAUSED", "mission paused by operator")
                    resp.success, resp.message = True, "paused"
                else:
                    resp.success, resp.message = False, f"nothing to pause in mode {self.mode.name}"
            elif c == MissionCommand.Request.RESUME:
                if level is not None and level >= SafetyState.LEVEL_SENSOR_FAULT:
                    resp.success, resp.message = False, f"safety not cleared ({self.safety.level_name})"
                elif self.mode == Mode.PAUSED:
                    self._resume()
                    resp.success, resp.message = True, "resumed"
                else:
                    resp.success, resp.message = False, f"not paused (mode {self.mode.name})"
            elif c == MissionCommand.Request.RETURN_HOME:
                if level is not None and level >= SafetyState.LEVEL_SENSOR_FAULT:
                    resp.success, resp.message = False, "safety not cleared"
                else:
                    self._abort_task("CANCELED", "operator sent the robot home")
                    self._cancel_leg()
                    self._go_home()
                    self.events.info("RETURN_HOME", "returning to the charging dock")
                    resp.success, resp.message = True, "returning home"
            elif c == MissionCommand.Request.CANCEL:
                had = self.task is not None or self.leg is not None
                self._abort_task("CANCELED", "canceled by operator")
                self._cancel_leg()
                if self.mode not in (Mode.EMERGENCY_STOP, Mode.SAFE_STOP):
                    self.mode = Mode.IDLE
                resp.success, resp.message = had, "canceled" if had else "no active task"
            elif c == MissionCommand.Request.CLEAR_QUEUE:
                n = len(self.queue.clear())
                self.events.info("QUEUE_CLEARED", f"{n} queued task(s) removed")
                resp.success, resp.message = True, f"{n} removed"
            else:
                resp.success, resp.message = False, "unknown command"
        return resp

    def _abort_task(self, code, message):
        if self.task is None:
            return
        self.task.state = TaskState.CANCELED
        self.task.error_code, self.task.message = code, message
        self.events.warn("TASK_CANCELED", f"{self.task.task_id}: {message}")
        self.task = None
        self.dwell_until = None

    # ------------------------------------------------------------ delivery action
    def _goal_delivery(self, goal):
        ok, why = validate_stops(list(goal.stops), self.stations)
        if not ok:
            self.events.warn("TASK_REJECTED", why)
            return GoalResponse.REJECT
        return GoalResponse.ACCEPT

    def _execute_delivery(self, handle):
        g = handle.request
        with self.lock:
            task, why = self._enqueue(list(g.stops), g.return_home, g.priority, "delivery_action", g.task_id)
        result = Delivery.Result()
        if task is None:
            result.success, result.error_code, result.message = False, "INVALID", why
            handle.abort()
            return result
        cancel_sent = False
        while rclpy.ok():
            with self.lock:
                state = task.state
                fb = Delivery.Feedback()
                fb.total_stops = len(task.stops)
                fb.stop_index = min(task.stop_index, len(task.stops))
                fb.current_stop = task.current_stop or ""
                fb.state = self._feedback_state(task)
                if self.leg and self.task is task:
                    fb.distance_remaining = float(self.leg.remaining)
                    fb.eta = float(self.leg.eta)
                    fb.recoveries = self.leg.recoveries
                    frac = leg_fraction(self.leg.initial_distance, self.leg.remaining)
                else:
                    frac = 0.0
                fb.progress = task_progress(task.stop_index, len(task.stops), frac)
            if state in (TaskState.SUCCEEDED, TaskState.FAILED, TaskState.CANCELED):
                break
            if handle.is_cancel_requested and not cancel_sent:
                cancel_sent = True
                with self.lock:
                    if self.task is task:
                        self._abort_task("CANCELED", "canceled by action client")
                        self._cancel_leg()
                        self.mode = Mode.IDLE
                    elif self.queue.remove(task.task_id):
                        task.state = TaskState.CANCELED
            handle.publish_feedback(fb)
            time.sleep(0.25)
        result.completed_stops = min(task.stop_index, len(task.stops))
        result.distance_travelled = float(task.distance)
        result.duration = float(max(0.0, self._now() - task.started)) if task.started else 0.0
        result.error_code = task.error_code
        result.message = task.message or state.name.lower()
        result.success = state == TaskState.SUCCEEDED
        if result.success:
            handle.succeed()
        elif state == TaskState.CANCELED and handle.is_cancel_requested:
            handle.canceled()
        else:
            handle.abort()
        return result

    def _feedback_state(self, task):
        if task.state == TaskState.QUEUED:
            return "WAITING_FOR_CHARGE" if self.charge_requested else "QUEUED"
        if self.mode == Mode.PAUSED:
            return "PAUSED"
        if self.dwell_until is not None:
            return "AT_STOP"
        return self.mode.name

    # -------------------------------------------------------------- outputs
    def _publish_state(self):
        msg = MissionState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "map"
        msg.mode = int(self.mode)
        msg.mode_name = self.mode.name
        msg.message = self.message
        msg.deliveries_completed = self.completed
        msg.deliveries_failed = self.failed
        msg.queue_length = len(self.queue)
        if self.leg:
            msg.target_station = self.leg.target
            msg.distance_remaining = float(self.leg.remaining)
            msg.eta = float(self.leg.eta)
            msg.recoveries = self.leg.recoveries
        if self.task:
            t = self.task
            msg.task = DeliveryTask(task_id=t.task_id, stops=list(t.stops), return_home=t.return_home,
                                    priority=t.priority, state=int(t.state), stop_index=min(t.stop_index, 255),
                                    source=t.source)
            frac = leg_fraction(self.leg.initial_distance, self.leg.remaining) if self.leg else 1.0
            if self.dwell_until is not None:
                frac = 0.0
            msg.task_progress = task_progress(t.stop_index, len(t.stops), frac)
        self.state_pub.publish(msg)

    def _publish_markers(self):
        arr = MarkerArray()
        colors = {"dock": (0.18, 0.85, 0.5), "pickup": (0.1, 0.65, 1.0), "dropoff": (1.0, 0.72, 0.0),
                  "restricted": (1.0, 0.3, 0.3), "waypoint": (0.8, 0.8, 0.8)}
        for i, (name, st) in enumerate(sorted(self.stations.items())):
            x, y, yaw = st["pose"]
            r, g, b = colors.get(st["kind"], (0.8, 0.8, 0.8))
            m = Marker()
            m.header.frame_id = "map"
            m.ns, m.id, m.type, m.action = "stations", i, Marker.CYLINDER, Marker.ADD
            m.pose.position.x, m.pose.position.y, m.pose.position.z = x, y, 0.01
            m.pose.orientation.w = 1.0
            m.scale.x = m.scale.y = 0.5
            m.scale.z = 0.02
            m.color.r, m.color.g, m.color.b, m.color.a = r, g, b, 0.6
            t = Marker()
            t.header.frame_id = "map"
            t.ns, t.id, t.type, t.action = "labels", i, Marker.TEXT_VIEW_FACING, Marker.ADD
            t.pose.position.x, t.pose.position.y, t.pose.position.z = x, y, 0.9
            t.pose.orientation.w = 1.0
            t.scale.z = 0.32
            t.color.r, t.color.g, t.color.b, t.color.a = r, g, b, 1.0
            t.text = name
            arr.markers += [m, t]
        self.marker_pub.publish(arr)

    # --------------------------------------------------------------- helpers
    def _pose_stamped(self, pose):
        ps = PoseStamped()
        ps.header.frame_id = "map"
        ps.header.stamp = self.get_clock().now().to_msg()
        ps.pose.position.x, ps.pose.position.y = float(pose[0]), float(pose[1])
        qx, qy, qz, qw = quaternion_from_yaw(pose[2])
        ps.pose.orientation.z, ps.pose.orientation.w = qz, qw
        return ps

    def _now(self):
        return self.get_clock().now().nanoseconds * 1e-9


def main(args=None):
    rclpy.init(args=args)
    node = MissionManager()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
