"""dashboard_bridge: serves AURORA CONTROL and connects it to ROS 2.

HTTP (default port 8080)
  GET  /                  web application (share/aurora_dashboard/web)
  GET  /api/stream        Server-Sent Events with live telemetry
  GET  /api/map           occupancy grid of /map as JSON
  GET  /api/camera.mjpg   front camera as MJPEG (ULTRA profile)
  POST /api/command       operator commands -> ROS services / actions

Everything shown in the dashboard comes from ROS topics of the running system.
"""
import base64
import io
import json
import math
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import rclpy
from ament_index_python.packages import get_package_share_directory
from diagnostic_msgs.msg import DiagnosticArray
from nav_msgs.msg import OccupancyGrid, Path
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import BatteryState, Image, LaserScan
from std_msgs.msg import String
from tf2_ros import Buffer, TransformException, TransformListener

from aurora_interfaces.action import Delivery
from aurora_interfaces.msg import MissionEvent, MissionState, RobotStatus, SafetyState
from aurora_interfaces.srv import EmergencyStop, InjectFault, MissionCommand, SetDestination
from aurora_dashboard.hub import EventHub
from aurora_dashboard.perception import ObstacleExtractor

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL, reliability=ReliabilityPolicy.RELIABLE)
EVENTS = QoSProfile(depth=50, durability=DurabilityPolicy.TRANSIENT_LOCAL, reliability=ReliabilityPolicy.RELIABLE)

try:
    from PIL import Image as PILImage
except ImportError:  # camera streaming is optional
    PILImage = None


def _yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def _decimate(points, max_points):
    if len(points) <= max_points:
        return points
    step = len(points) / float(max_points)
    out = [points[int(i * step)] for i in range(max_points)]
    out[-1] = points[-1]
    return out


class DashboardBridge(Node):
    def __init__(self):
        super().__init__("dashboard_bridge")
        self.cb = ReentrantCallbackGroup()
        self.port = self.declare_parameter("port", 8080).value
        self.host = self.declare_parameter("host", "0.0.0.0").value
        self.profile = self.declare_parameter("profile", "ultra").value
        self.camera_enabled = self.declare_parameter("camera", True).value
        web = self.declare_parameter("web_root", "").value
        self.web_root = web or os.path.join(get_package_share_directory("aurora_dashboard"), "web")
        self.stations = self._load_stations()

        self.hub = EventHub(history_streams=("event",))
        self.lock = threading.Lock()
        self.map_json = None
        self.obstacles = ObstacleExtractor()
        self.camera_jpeg = None
        self.camera_seq = 0
        self.camera_clients = 0
        self.camera_sub = None
        self.delivery_goals = {}

        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        sub = lambda t, typ, cb, qos=10: self.create_subscription(typ, t, cb, qos, callback_group=self.cb)  # noqa
        sub("/aurora/status", RobotStatus, self._on_status)
        sub("/aurora/safety/state", SafetyState, self._on_safety)
        sub("/aurora/mission/state", MissionState, self._on_mission, LATCHED)
        sub("/aurora/battery", BatteryState, self._on_battery)
        sub("/aurora/events", MissionEvent, self._on_event, EVENTS)
        sub("/plan", Path, self._on_plan)
        sub("/aurora/trail", Path, self._on_trail, LATCHED)
        sub("/scan", LaserScan, self._on_scan, qos_profile_sensor_data)
        sub("/diagnostics", DiagnosticArray, self._on_diagnostics)
        sub("/map", OccupancyGrid, self._on_map, LATCHED)
        sub("/aurora/sim/state", String, self._on_sim_state)

        self.cli_dest = self.create_client(SetDestination, "/aurora/set_destination", callback_group=self.cb)
        self.cli_cmd = self.create_client(MissionCommand, "/aurora/mission/command", callback_group=self.cb)
        self.cli_estop = self.create_client(EmergencyStop, "/aurora/safety/emergency_stop", callback_group=self.cb)
        self.cli_fault = self.create_client(InjectFault, "/aurora/sim/inject_fault", callback_group=self.cb)
        self.delivery = ActionClient(self, Delivery, "/aurora/delivery", callback_group=self.cb)

        self.hub.publish("meta", {"profile": self.profile, "camera": bool(self.camera_enabled),
                                  "stations": self.stations, "version": "1.0.0"})
        self.create_timer(1.0, self._heartbeat, callback_group=self.cb)
        self.server = ThreadingHTTPServer((self.host, self.port), self._handler_class())
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.get_logger().info(f"AURORA CONTROL on http://localhost:{self.port}")

    # ------------------------------------------------------------------ setup
    def _load_stations(self):
        names = self.declare_parameter("stations.names", [""]).value
        out = []
        for n in names:
            if not n:
                continue
            pose = self.declare_parameter(f"stations.{n}.pose", [0.0, 0.0, 0.0]).value
            kind = self.declare_parameter(f"stations.{n}.kind", "pickup").value
            label = self.declare_parameter(f"stations.{n}.label", n).value
            out.append({"name": n, "x": pose[0], "y": pose[1], "yaw": pose[2], "kind": kind, "label": label})
        return out

    # -------------------------------------------------------------- ROS input
    def _on_status(self, m: RobotStatus):
        self.hub.publish("status", {
            "t": m.header.stamp.sec + m.header.stamp.nanosec * 1e-9,
            "x": m.x, "y": m.y, "yaw": m.yaw, "localized": m.localized, "loc_err": m.localization_error,
            "v": m.linear_velocity, "w": m.angular_velocity, "cmd_v": m.commanded_linear,
            "cmd_w": m.commanded_angular, "odometer": m.odometer,
            "battery": m.battery_percent, "voltage": m.battery_voltage, "current": m.battery_current,
            "power": m.power, "charging": m.charging,
            "mode": m.mode, "mode_name": m.mode_name, "task_id": m.task_id, "target": m.target_station,
            "progress": m.task_progress, "remaining": m.distance_remaining,
            "completed": m.deliveries_completed, "failed": m.deliveries_failed,
            "safety": m.safety_level, "safety_reason": m.safety_reason, "speed_limit": m.speed_limit,
            "min_dist": m.min_obstacle_distance if math.isfinite(m.min_obstacle_distance) else None,
        }, min_interval=0.08)

    def _on_safety(self, m: SafetyState):
        self.hub.publish("safety", {
            "level": m.level, "name": m.level_name, "reason": m.reason, "limit": m.speed_limit,
            "min_dist": m.min_obstacle_distance if math.isfinite(m.min_obstacle_distance) else None,
            "estop": m.estop_latched, "lidar_ok": m.lidar_ok, "tof_front_ok": m.tof_front_ok,
            "tof_rear_ok": m.tof_rear_ok, "odom_ok": m.odom_ok, "lidar_age": m.lidar_age,
        }, min_interval=0.2)

    def _on_mission(self, m: MissionState):
        self.hub.publish("mission", {
            "mode": m.mode, "mode_name": m.mode_name, "message": m.message,
            "task": {"id": m.task.task_id, "stops": list(m.task.stops), "index": m.task.stop_index,
                     "return_home": m.task.return_home, "source": m.task.source} if m.task.task_id else None,
            "target": m.target_station, "progress": m.task_progress, "remaining": m.distance_remaining,
            "eta": m.eta, "completed": m.deliveries_completed, "failed": m.deliveries_failed,
            "queue": m.queue_length, "recoveries": m.recoveries,
        })

    def _on_battery(self, m: BatteryState):
        self.hub.publish("battery", {"percent": m.percentage * 100.0, "voltage": m.voltage, "current": m.current,
                                     "charge_ah": m.charge, "capacity_ah": m.capacity, "temp": m.temperature,
                                     "status": m.power_supply_status}, min_interval=0.4)

    def _on_event(self, m: MissionEvent):
        self.hub.publish("event", {"t": m.stamp.sec + m.stamp.nanosec * 1e-9, "severity": m.severity,
                                   "source": m.source, "code": m.code, "message": m.message})

    def _on_plan(self, m: Path):
        pts = [(round(p.pose.position.x, 2), round(p.pose.position.y, 2)) for p in m.poses]
        self.hub.publish("plan", {"points": _decimate(pts, 220)}, min_interval=0.4)

    def _on_trail(self, m: Path):
        pts = [(round(p.pose.position.x, 2), round(p.pose.position.y, 2)) for p in m.poses]
        self.hub.publish("trail", {"points": _decimate(pts, 600)}, min_interval=0.9)

    def _on_scan(self, m: LaserScan):
        try:
            tr = self.tf.lookup_transform("map", m.header.frame_id, rclpy.time.Time())
        except TransformException:
            return
        tx, ty = tr.transform.translation.x, tr.transform.translation.y
        yaw = _yaw(tr.transform.rotation)
        c, s = math.cos(yaw), math.sin(yaw)
        pts = []
        step = max(1, len(m.ranges) // 240)
        for i in range(0, len(m.ranges), step):
            r = m.ranges[i]
            if not (m.range_min < r < m.range_max):
                continue
            a = m.angle_min + i * m.angle_increment
            lx, ly = r * math.cos(a), r * math.sin(a)
            pts.append((round(tx + c * lx - s * ly, 2), round(ty + s * lx + c * ly, 2)))
        obstacles = self.obstacles.extract(pts)
        self.hub.publish("scan", {"origin": [round(tx, 2), round(ty, 2)], "points": pts, "obstacles": obstacles},
                         min_interval=0.25)

    def _on_map(self, m: OccupancyGrid):
        raw = bytes((v & 0xFF) for v in m.data)
        self.obstacles.set_map(m.info.width, m.info.height, m.info.resolution,
                               m.info.origin.position.x, m.info.origin.position.y, m.data)
        self.map_json = json.dumps({
            "width": m.info.width, "height": m.info.height, "resolution": m.info.resolution,
            "origin": [m.info.origin.position.x, m.info.origin.position.y],
            "data": base64.b64encode(raw).decode(),
        }).encode()
        self.hub.publish("map_ready", {"width": m.info.width, "height": m.info.height})

    def _on_diagnostics(self, m: DiagnosticArray):
        items = []
        for st in m.status:
            items.append({"name": st.name, "level": int.from_bytes(st.level, "little") if isinstance(st.level, bytes)
                          else int(st.level), "message": st.message,
                          "values": {kv.key: kv.value for kv in st.values}})
        self.hub.publish("diagnostics", {"items": items}, min_interval=0.9)

    def _on_sim_state(self, m: String):
        try:
            self.hub.publish("sim", json.loads(m.data), min_interval=0.2)
        except ValueError:
            pass

    def _on_camera(self, m: Image):
        if PILImage is None or self.camera_clients <= 0:
            return
        try:
            mode = {"rgb8": "RGB", "bgr8": "RGB", "rgba8": "RGBA", "mono8": "L"}.get(m.encoding)
            if mode is None:
                return
            img = PILImage.frombuffer(mode, (m.width, m.height), bytes(m.data), "raw", mode, m.step, 1)
            if m.encoding == "bgr8":
                b, g, r = img.split()
                img = PILImage.merge("RGB", (r, g, b))
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=72)
            with self.lock:
                self.camera_jpeg = buf.getvalue()
                self.camera_seq += 1
        except Exception as exc:  # keep the bridge alive on odd frames
            self.get_logger().debug(f"camera frame skipped: {exc}")

    def _camera_attach(self, delta):
        with self.lock:
            self.camera_clients += delta
            want = self.camera_clients > 0 and self.camera_enabled
        if want and self.camera_sub is None:
            self.camera_sub = self.create_subscription(Image, "/aurora/camera/image", self._on_camera,
                                                       qos_profile_sensor_data, callback_group=self.cb)
        elif not want and self.camera_sub is not None:
            self.destroy_subscription(self.camera_sub)
            self.camera_sub = None

    def _heartbeat(self):
        now = self.get_clock().now().nanoseconds * 1e-9
        self.hub.publish("heartbeat", {"sim_time": now, "clients": self.hub.client_count,
                                       "services": {"mission": self.cli_cmd.service_is_ready(),
                                                    "estop": self.cli_estop.service_is_ready(),
                                                    "delivery": self.delivery.server_is_ready(),
                                                    "sim": self.cli_fault.service_is_ready()}})

    # -------------------------------------------------------------- commands
    def _call(self, client, request, timeout=4.0):
        if not client.wait_for_service(timeout_sec=1.0):
            return None, "service not available"
        done = threading.Event()
        fut = client.call_async(request)
        fut.add_done_callback(lambda _f: done.set())
        if not done.wait(timeout):
            return None, "timeout"
        return fut.result(), ""

    def command(self, cmd: dict):
        kind = cmd.get("type")
        if kind == "goto":
            req = SetDestination.Request(station=str(cmd.get("station", "")))
            res, err = self._call(self.cli_dest, req)
            return {"ok": bool(res and res.accepted), "message": res.message if res else err,
                    "task_id": res.task_id if res else ""}
        if kind == "mission":
            if not self.delivery.wait_for_server(timeout_sec=1.0):
                return {"ok": False, "message": "delivery action server not available"}
            goal = Delivery.Goal(stops=[str(s) for s in cmd.get("stops", [])],
                                 return_home=bool(cmd.get("return_home", True)),
                                 priority=int(cmd.get("priority", 0)))
            done = threading.Event()
            box = {}

            def accepted(fut):
                box["handle"] = fut.result()
                done.set()
            self.delivery.send_goal_async(goal, feedback_callback=self._on_delivery_feedback).add_done_callback(accepted)
            if not done.wait(4.0):
                return {"ok": False, "message": "timeout"}
            handle = box["handle"]
            if not handle.accepted:
                return {"ok": False, "message": "mission rejected (check the stations)"}
            handle.get_result_async().add_done_callback(self._on_delivery_result)
            return {"ok": True, "message": "mission accepted"}
        if kind in ("pause", "resume", "home", "cancel", "clear"):
            code = {"pause": 0, "resume": 1, "home": 2, "cancel": 3, "clear": 4}[kind]
            res, err = self._call(self.cli_cmd, MissionCommand.Request(command=code))
            return {"ok": bool(res and res.success), "message": res.message if res else err}
        if kind == "estop":
            req = EmergencyStop.Request(engage=bool(cmd.get("engage", True)), source="dashboard",
                                        reason=str(cmd.get("reason", "operator button")))
            res, err = self._call(self.cli_estop, req)
            return {"ok": bool(res and res.success), "latched": bool(res and res.latched),
                    "message": res.message if res else err}
        if kind == "fault":
            req = InjectFault.Request(fault=str(cmd.get("fault", "")), active=bool(cmd.get("active", True)),
                                      value=float(cmd.get("value", 0.0)))
            res, err = self._call(self.cli_fault, req, timeout=8.0)
            return {"ok": bool(res and res.success), "message": res.message if res else err}
        return {"ok": False, "message": f"unknown command {kind}"}

    def _on_delivery_feedback(self, fb):
        f = fb.feedback
        self.hub.publish("delivery", {"state": f.state, "index": f.stop_index, "total": f.total_stops,
                                      "stop": f.current_stop, "remaining": f.distance_remaining,
                                      "progress": f.progress, "eta": f.eta}, min_interval=0.3)

    def _on_delivery_result(self, fut):
        r = fut.result().result
        self.hub.publish("delivery_result", {"success": r.success, "stops": r.completed_stops,
                                             "distance": r.distance_travelled, "duration": r.duration,
                                             "error": r.error_code, "message": r.message})

    # ------------------------------------------------------------------ http
    def _handler_class(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def _send(self, code, body: bytes, ctype="application/json", extra=None):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = urlparse(self.path).path
                if path == "/api/stream":
                    return self._stream()
                if path == "/api/map":
                    if bridge.map_json is None:
                        return self._send(503, b'{"error":"map not received yet"}')
                    return self._send(200, bridge.map_json)
                if path == "/api/camera.mjpg":
                    return self._mjpeg()
                if path == "/api/health":
                    return self._send(200, json.dumps({"ok": True, "clients": bridge.hub.client_count}).encode())
                self._static(path)

            def do_POST(self):
                if urlparse(self.path).path != "/api/command":
                    return self._send(404, b'{"error":"not found"}')
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    cmd = json.loads(self.rfile.read(n) or b"{}")
                    result = bridge.command(cmd)
                except Exception as exc:
                    result = {"ok": False, "message": f"bad request: {exc}"}
                self._send(200, json.dumps(result).encode())

            def _static(self, path):
                rel = "index.html" if path in ("", "/") else path.lstrip("/")
                full = os.path.realpath(os.path.join(bridge.web_root, rel))
                if not full.startswith(os.path.realpath(bridge.web_root)) or not os.path.isfile(full):
                    return self._send(404, b"not found", "text/plain")
                with open(full, "rb") as f:
                    body = f.read()
                ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                self._send(200, body, ctype)

            def _stream(self):
                q = bridge.hub.add_client()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                try:
                    while rclpy.ok():
                        try:
                            data = q.get(timeout=10.0)
                        except Exception:
                            data = b": keep-alive\n\n"
                        self.wfile.write(data)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    bridge.hub.remove_client(q)

            def _mjpeg(self):
                if not bridge.camera_enabled or PILImage is None:
                    return self._send(404, b'{"error":"camera disabled in this profile"}')
                bridge._camera_attach(+1)
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                last = -1
                try:
                    while rclpy.ok():
                        with bridge.lock:
                            seq, jpg = bridge.camera_seq, bridge.camera_jpeg
                        if jpg is None or seq == last:
                            time.sleep(0.04)
                            continue
                        last = seq
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    bridge._camera_attach(-1)

        return Handler

    def shutdown(self):
        self.server.shutdown()


def main(args=None):
    rclpy.init(args=args)
    node = DashboardBridge()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
