"""Cinematic camera for the demo video.

Spawns a 1920x1080 camera sensor into the running Gazebo world, moves it
along a shot (orbit / chase / top / dolly) around the live robot pose and
stores the rendered frames, stamped with simulation time, as PNG files.
The frames are pure simulation output: nothing is drawn on top here.

    ros2 run aurora_simulation cinematic_director --ros-args -p shot:=orbit -p duration:=12.0
"""
import math
import os
import shutil
import subprocess
import threading

import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from tf2_ros import Buffer, TransformException, TransformListener

try:
    from ros_gz_interfaces.srv import SetEntityPose
except ImportError:
    SetEntityPose = None
try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

CAMERA_SDF = """<?xml version="1.0"?>
<sdf version="1.9">
  <model name="cinecam">
    <static>true</static>
    <link name="link">
      <sensor name="cinecam" type="camera">
        <topic>/aurora/cinecam/image</topic>
        <update_rate>{fps}</update_rate>
        <always_on>true</always_on>
        <camera>
          <horizontal_fov>{fov}</horizontal_fov>
          <image><width>{w}</width><height>{h}</height><format>R8G8B8</format></image>
          <clip><near>0.05</near><far>120</far></clip>
        </camera>
      </sensor>
    </link>
  </model>
</sdf>
"""


def look_at(px, py, pz, tx, ty, tz):
    """Roll-pitch-yaw of a camera (X forward) at p looking at t."""
    dx, dy, dz = tx - px, ty - py, tz - pz
    yaw = math.atan2(dy, dx)
    pitch = -math.atan2(dz, math.hypot(dx, dy))
    return yaw, pitch


def quat(roll, pitch, yaw):
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (sr * cp * cy - cr * sp * sy, cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy, cr * cp * cy + sr * sp * sy)


def shot_pose(shot, t, robot, duration):
    """Camera position and look-at target for time t of a shot."""
    rx, ry, ryaw = robot
    u = t / max(duration, 1e-3)
    if shot == "orbit":
        a = -2.2 + 1.6 * u
        d = 6.5 - 1.5 * u
        return (rx + d * math.cos(a), ry + d * math.sin(a), 2.2 + 0.8 * math.sin(u * math.pi)), (rx, ry, 0.35)
    if shot == "chase":
        return ((rx - 2.4 * math.cos(ryaw), ry - 2.4 * math.sin(ryaw), 1.2),
                (rx + 1.5 * math.cos(ryaw), ry + 1.5 * math.sin(ryaw), 0.35))
    if shot == "low":
        side = ryaw + math.pi / 2
        return ((rx + 1.6 * math.cos(ryaw) + 1.2 * math.cos(side), ry + 1.6 * math.sin(ryaw) + 1.2 * math.sin(side), 0.25),
                (rx, ry, 0.3))
    if shot == "top":
        return (rx * 0.5 - 0.01, ry * 0.5, 30.0), (rx * 0.5, ry * 0.5, 0.0)
    if shot == "establish":
        a = -2.5 + 0.9 * u
        return (16.0 * math.cos(a), 12.0 * math.sin(a), 11.0 - 3.0 * u), (0.0, 0.0, 0.5)
    raise ValueError(f"unknown shot {shot}")


class CinematicDirector(Node):
    def __init__(self):
        super().__init__("cinematic_director")
        p = lambda n, d: self.declare_parameter(n, d).value  # noqa: E731
        self.shot = p("shot", "orbit")
        self.duration = float(p("duration", 10.0))
        self.fps = int(p("fps", 30))
        self.width, self.height = int(p("width", 1920)), int(p("height", 1080))
        self.out = os.path.expanduser(p("output", f"~/aurora_media/frames/{self.shot}"))
        self.world = p("world_name", "warehouse")
        os.makedirs(self.out, exist_ok=True)
        self.cb = ReentrantCallbackGroup()
        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        self.robot = (0.0, 0.0, 0.0)
        self.t0 = None
        self.frames = 0
        self.done = threading.Event()
        self.bridge = None
        self.pose_cli = self.create_client(SetEntityPose, f"/world/{self.world}/set_pose", callback_group=self.cb) \
            if SetEntityPose else None
        self._spawn()
        self.create_subscription(Image, "/aurora/cinecam/image", self._on_image, qos_profile_sensor_data,
                                 callback_group=self.cb)
        self.create_timer(1.0 / 60.0, self._move, callback_group=self.cb)

    def _spawn(self):
        sdf = CAMERA_SDF.format(fps=self.fps, fov=1.0 if self.shot != "top" else 0.9, w=self.width, h=self.height)
        subprocess.run(["ros2", "run", "ros_gz_sim", "create", "-world", self.world, "-name", "cinecam",
                        "-string", sdf, "-z", "3"], check=False, capture_output=True, timeout=60)
        self.bridge = subprocess.Popen(["ros2", "run", "ros_gz_bridge", "parameter_bridge",
                                        "/aurora/cinecam/image@sensor_msgs/msg/Image[gz.msgs.Image",
                                        "--ros-args", "-r", "__node:=cinecam_bridge"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def _move(self):
        try:
            tr = self.tf.lookup_transform("map", "base_footprint", rclpy.time.Time())
            q = tr.transform.rotation
            self.robot = (tr.transform.translation.x, tr.transform.translation.y,
                          math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z)))
        except TransformException:
            pass
        now = self._now()
        t = 0.0 if self.t0 is None else now - self.t0
        (px, py, pz), (tx, ty, tz) = shot_pose(self.shot, min(t, self.duration), self.robot, self.duration)
        yaw, pitch = look_at(px, py, pz, tx, ty, tz)
        self._set_pose(px, py, pz, quat(0.0, pitch, yaw))

    def _set_pose(self, x, y, z, q):
        if self.pose_cli is not None and self.pose_cli.service_is_ready():
            req = SetEntityPose.Request()
            req.entity.name = "cinecam"
            req.pose.position.x, req.pose.position.y, req.pose.position.z = x, y, z
            req.pose.orientation.x, req.pose.orientation.y, req.pose.orientation.z, req.pose.orientation.w = q
            self.pose_cli.call_async(req)
        elif shutil.which("gz"):
            subprocess.Popen(["gz", "service", "-s", f"/world/{self.world}/set_pose", "--reqtype", "gz.msgs.Pose",
                              "--reptype", "gz.msgs.Boolean", "--timeout", "300", "--req",
                              f'name: "cinecam", position: {{x: {x}, y: {y}, z: {z}}}, '
                              f'orientation: {{x: {q[0]}, y: {q[1]}, z: {q[2]}, w: {q[3]}}}'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _on_image(self, msg: Image):
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        if self.t0 is None:
            self.t0 = stamp
            self.get_logger().info(f"recording shot '{self.shot}' for {self.duration:.1f} s of sim time")
        if stamp - self.t0 > self.duration:
            self.done.set()
            return
        if PILImage is None:
            return
        img = PILImage.frombuffer("RGB", (msg.width, msg.height), bytes(msg.data), "raw", "RGB", msg.step, 1)
        img.save(os.path.join(self.out, f"frame_{self.frames:05d}.png"), compress_level=1)
        self.frames += 1

    def close(self):
        if self.bridge:
            self.bridge.terminate()
        subprocess.run(["gz", "service", "-s", f"/world/{self.world}/remove", "--reqtype", "gz.msgs.Entity",
                        "--reptype", "gz.msgs.Boolean", "--timeout", "2000", "--req", 'name: "cinecam", type: MODEL'],
                       check=False, capture_output=True)


def main(args=None):
    rclpy.init(args=args)
    node = CinematicDirector()
    ex = MultiThreadedExecutor(num_threads=3)
    ex.add_node(node)
    threading.Thread(target=ex.spin, daemon=True).start()
    try:
        node.done.wait()
        node.get_logger().info(f"{node.frames} frames written to {node.out}")
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.close()
        ex.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
