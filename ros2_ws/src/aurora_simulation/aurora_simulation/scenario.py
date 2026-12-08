"""Reproducible demo scenarios with automatic verdicts.

    ros2 run aurora_simulation scenario A      # NORMAL DELIVERY
    ros2 run aurora_simulation scenario B      # DYNAMIC OBSTACLE
    ros2 run aurora_simulation scenario C      # LOW BATTERY
    ros2 run aurora_simulation scenario D      # EMERGENCY STOP
    ros2 run aurora_simulation scenario E      # SENSOR FAILURE
    ros2 run aurora_simulation scenario F      # UNREACHABLE GOAL
    ros2 run aurora_simulation scenario all

Each scenario drives the real system through its public interfaces only
(services, actions, topics) and checks what the system reports back.
A JSON report is written to ~/.ros/aurora_scenarios/.
"""
import json
import math
import os
import sys
import threading
import time

import rclpy
from rclpy.action import ActionClient
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

from aurora_interfaces.action import Delivery
from aurora_interfaces.msg import MissionEvent, MissionState, RobotStatus, SafetyState
from aurora_interfaces.srv import EmergencyStop, InjectFault, MissionCommand, SetDestination

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL, reliability=ReliabilityPolicy.RELIABLE)
EVENTS = QoSProfile(depth=50, durability=DurabilityPolicy.TRANSIENT_LOCAL, reliability=ReliabilityPolicy.RELIABLE)
TITLES = {"A": "NORMAL DELIVERY", "B": "DYNAMIC OBSTACLE", "C": "LOW BATTERY",
          "D": "EMERGENCY STOP", "E": "SENSOR FAILURE", "F": "UNREACHABLE GOAL"}


class ScenarioFailed(Exception):
    pass


class Runner(Node):
    def __init__(self):
        super().__init__("scenario_runner")
        self.status = None
        self.mission = None
        self.safety = None
        self.events = []
        self.max_level = 0
        self.min_dist = math.inf
        self.checks = []
        self.create_subscription(RobotStatus, "/aurora/status", self._on_status, 10)
        self.create_subscription(MissionState, "/aurora/mission/state", lambda m: setattr(self, "mission", m), LATCHED)
        self.create_subscription(SafetyState, "/aurora/safety/state", self._on_safety, 10)
        self.create_subscription(MissionEvent, "/aurora/events", lambda m: self.events.append(m), EVENTS)
        self.cli_dest = self.create_client(SetDestination, "/aurora/set_destination")
        self.cli_cmd = self.create_client(MissionCommand, "/aurora/mission/command")
        self.cli_estop = self.create_client(EmergencyStop, "/aurora/safety/emergency_stop")
        self.cli_fault = self.create_client(InjectFault, "/aurora/sim/inject_fault")
        self.delivery = ActionClient(self, Delivery, "/aurora/delivery")

    # ------------------------------------------------------------- plumbing
    def _on_status(self, m):
        self.status = m

    def _on_safety(self, m):
        self.safety = m
        self.max_level = max(self.max_level, m.level)
        if math.isfinite(m.min_obstacle_distance):
            self.min_dist = min(self.min_dist, m.min_obstacle_distance)

    def log(self, text):
        print(f"  [{time.strftime('%H:%M:%S')}] {text}", flush=True)

    def check(self, name, ok, detail=""):
        self.checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"    {'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)
        if not ok:
            raise ScenarioFailed(name)

    def wait_for(self, cond, timeout, what):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            try:
                if cond():
                    return True
            except AttributeError:
                pass
            time.sleep(0.2)
        self.log(f"timeout while waiting for: {what}")
        return False

    def call(self, client, req, timeout=10.0):
        if not client.wait_for_service(timeout_sec=10.0):
            raise ScenarioFailed(f"service {client.srv_name} not available")
        fut = client.call_async(req)
        t0 = time.monotonic()
        while not fut.done() and time.monotonic() - t0 < timeout:
            time.sleep(0.05)
        if not fut.done():
            raise ScenarioFailed(f"{client.srv_name} timed out")
        return fut.result()

    def send_delivery(self, stops, return_home=False):
        if not self.delivery.wait_for_server(timeout_sec=10.0):
            raise ScenarioFailed("delivery action server not available")
        box = {}
        ev = threading.Event()
        self.delivery.send_goal_async(Delivery.Goal(stops=stops, return_home=return_home)).add_done_callback(
            lambda f: (box.__setitem__("h", f.result()), ev.set()))
        ev.wait(10.0)
        handle = box.get("h")
        if handle is None or not handle.accepted:
            raise ScenarioFailed("delivery goal rejected")
        res = {}
        done = threading.Event()
        handle.get_result_async().add_done_callback(lambda f: (res.__setitem__("r", f.result().result), done.set()))
        return handle, res, done

    def event_seen(self, code, since):
        return any(e.code == code and e.stamp.sec + e.stamp.nanosec * 1e-9 >= since for e in self.events)

    def sim_now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def mode(self):
        return self.mission.mode_name if self.mission else "?"

    def speed(self):
        return abs(self.status.linear_velocity) if self.status else 0.0

    def prepare(self):
        self.wait_for(lambda: self.status is not None and self.mission is not None and self.safety is not None,
                      60, "system telemetry")
        self.check("system is up", self.status is not None and self.mission is not None)
        if self.safety.estop_latched:
            self.call(self.cli_estop, EmergencyStop.Request(engage=False, source="scenario"))
        if self.mode() == "PAUSED":
            self.call(self.cli_cmd, MissionCommand.Request(command=MissionCommand.Request.CANCEL))
        self.wait_for(lambda: self.mode() in ("IDLE", "CHARGING"), 30, "robot idle")
        self.max_level, self.min_dist = 0, math.inf

    # ------------------------------------------------------------- scenarios
    def scenario_A(self):
        start_done = self.mission.deliveries_completed
        self.log("order: RACK_A -> DISPATCH_2")
        _, res, done = self.send_delivery(["RACK_A", "DISPATCH_2"])
        self.check("robot starts navigating", self.wait_for(lambda: self.mode() == "NAVIGATING", 20, "NAVIGATING"))
        self.check("robot moves", self.wait_for(lambda: self.speed() > 0.15, 30, "speed > 0.15"))
        done.wait(360)
        r = res.get("r")
        self.check("delivery succeeded", r is not None and r.success,
                   f"{r.completed_stops if r else 0} stops, {r.distance_travelled if r else 0:.1f} m, "
                   f"{r.duration if r else 0:.0f} s")
        self.check("counter incremented", self.mission.deliveries_completed == start_done + 1)

    def scenario_B(self):
        self.log("order: RACK_C -> DISPATCH_1, pallet cart will block the aisle")
        _, res, done = self.send_delivery(["RACK_C", "DISPATCH_1"])
        self.check("robot moves", self.wait_for(lambda: self.speed() > 0.2, 40, "moving"))
        time.sleep(6.0)
        r = self.call(self.cli_fault, InjectFault.Request(fault="obstacle", active=True))
        self.check("obstacle injected", r.success, r.message)
        self.check("obstacle detected by the safety field",
                   self.wait_for(lambda: self.max_level >= SafetyState.LEVEL_WARNING, 20, "warning field"),
                   f"closest {self.min_dist:.2f} m")
        self.check("no collision", self.min_dist > 0.05, f"closest approach {self.min_dist:.2f} m")
        done.wait(420)
        rr = res.get("r")
        self.check("route rebuilt and delivery completed", rr is not None and rr.success,
                   f"{rr.distance_travelled if rr else 0:.1f} m")
        self.call(self.cli_fault, InjectFault.Request(fault="obstacle", active=False))

    def scenario_C(self):
        t0 = self.sim_now()
        self.call(self.cli_fault, InjectFault.Request(fault="battery_drain", active=True, value=60.0))
        self.log("battery drain x60, order: DISPATCH_3")
        self.send_delivery(["DISPATCH_3"])
        self.check("low battery detected",
                   self.wait_for(lambda: self.event_seen("LOW_BATTERY", t0), 300, "LOW_BATTERY event"),
                   f"battery {self.status.battery_percent:.0f}%")
        self.call(self.cli_fault, InjectFault.Request(fault="battery_drain", active=False))
        self.check("returns to the dock", self.wait_for(lambda: self.mode() == "RETURNING", 20, "RETURNING"))
        self.check("charging on the dock", self.wait_for(lambda: self.status.charging, 300, "charging"),
                   f"at ({self.status.x:.1f}, {self.status.y:.1f})")
        b0 = self.status.battery_percent
        time.sleep(8.0)
        self.check("state of charge rises", self.status.battery_percent > b0,
                   f"{b0:.1f}% -> {self.status.battery_percent:.1f}%")

    def scenario_D(self):
        _, res, done = self.send_delivery(["RACK_B", "DISPATCH_2"])
        self.check("robot moves", self.wait_for(lambda: self.speed() > 0.25, 40, "moving"))
        time.sleep(3.0)
        t0 = time.monotonic()
        self.call(self.cli_estop, EmergencyStop.Request(engage=True, source="scenario", reason="test button"))
        self.check("e-stop latched", self.wait_for(lambda: self.safety.estop_latched, 3, "latched"))
        stopped = self.wait_for(lambda: self.speed() < 0.02, 5, "standstill")
        self.check("robot stops", stopped, f"in {time.monotonic() - t0:.2f} s")
        self.check("mission in EMERGENCY_STOP", self.wait_for(lambda: self.mode() == "EMERGENCY_STOP", 3, "mode"))
        r = self.call(self.cli_cmd, MissionCommand.Request(command=MissionCommand.Request.RESUME))
        self.check("resume refused while latched", not r.success, r.message)
        time.sleep(2.0)
        self.check("still standing", self.speed() < 0.02)
        r = self.call(self.cli_estop, EmergencyStop.Request(engage=False, source="scenario"))
        self.check("guarded reset accepted", r.success and not r.latched, r.message)
        self.check("motion locked until RESUME", self.wait_for(lambda: self.mode() == "PAUSED", 5, "PAUSED"))
        r = self.call(self.cli_cmd, MissionCommand.Request(command=MissionCommand.Request.RESUME))
        self.check("operator resume", r.success, r.message)
        done.wait(360)
        self.check("delivery completed after reset", res.get("r") is not None and res["r"].success)

    def scenario_E(self):
        _, res, done = self.send_delivery(["RACK_A", "DISPATCH_1"])
        self.check("robot moves", self.wait_for(lambda: self.speed() > 0.25, 40, "moving"))
        time.sleep(3.0)
        r = self.call(self.cli_fault, InjectFault.Request(fault="lidar_dropout", active=True))
        self.check("lidar driver stopped", r.success, r.message)
        self.check("watchdog reports SENSOR_FAULT",
                   self.wait_for(lambda: self.safety.level == SafetyState.LEVEL_SENSOR_FAULT, 5, "SENSOR_FAULT"),
                   self.safety.reason)
        self.check("robot in SAFE_STOP", self.wait_for(lambda: self.mode() == "SAFE_STOP", 3, "SAFE_STOP"))
        self.check("robot stops", self.wait_for(lambda: self.speed() < 0.02, 5, "standstill"))
        self.check("lidar restarted by the supervisor",
                   self.wait_for(lambda: self.safety.lidar_ok, 40, "lidar back"))
        self.check("motion locked until RESUME", self.wait_for(lambda: self.mode() == "PAUSED", 5, "PAUSED"))
        r = self.call(self.cli_cmd, MissionCommand.Request(command=MissionCommand.Request.RESUME))
        self.check("operator resume", r.success, r.message)
        done.wait(360)
        self.check("delivery completed after recovery", res.get("r") is not None and res["r"].success)

    def scenario_F(self):
        failed0 = self.mission.deliveries_failed
        t0 = self.sim_now()
        r = self.call(self.cli_dest, SetDestination.Request(station="HAZMAT_CAGE"))
        self.check("order accepted for validation", r.accepted, r.task_id)
        self.check("planner reports UNREACHABLE",
                   self.wait_for(lambda: self.event_seen("UNREACHABLE", t0), 30, "UNREACHABLE"))
        self.check("task marked failed", self.wait_for(lambda: self.mission.deliveries_failed == failed0 + 1, 5, "failed"))
        self.check("robot idle and safe", self.wait_for(lambda: self.mode() == "IDLE", 5, "IDLE") and self.speed() < 0.05)


def main():
    which = (sys.argv[1] if len(sys.argv) > 1 else "A").upper()
    order = list("ABCDEF") if which == "ALL" else [which]
    rclpy.init()
    node = Runner()
    ex = MultiThreadedExecutor(num_threads=3)
    ex.add_node(node)
    threading.Thread(target=ex.spin, daemon=True).start()
    out_dir = os.path.expanduser("~/.ros/aurora_scenarios")
    os.makedirs(out_dir, exist_ok=True)
    summary = []
    for sid in order:
        if sid not in TITLES:
            print(f"unknown scenario {sid}")
            continue
        print(f"\n=== SCENARIO {sid}: {TITLES[sid]} ===", flush=True)
        node.checks = []
        t0 = time.time()
        verdict = "PASS"
        try:
            node.prepare()
            getattr(node, f"scenario_{sid}")()
        except ScenarioFailed as exc:
            verdict = f"FAIL ({exc})"
        report = {"scenario": sid, "title": TITLES[sid], "verdict": verdict, "duration_s": round(time.time() - t0, 1),
                  "checks": node.checks, "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
        with open(os.path.join(out_dir, f"scenario_{sid}.json"), "w") as f:
            json.dump(report, f, indent=2)
        summary.append((sid, verdict))
        print(f"=== {sid}: {verdict} ({report['duration_s']} s) ===", flush=True)
    print("\nSUMMARY")
    for sid, v in summary:
        print(f"  {sid} {TITLES[sid]:<18} {v}")
    ex.shutdown()
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if all(v == "PASS" for _, v in summary) else 1)


if __name__ == "__main__":
    main()
