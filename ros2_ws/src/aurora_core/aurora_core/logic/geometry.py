"""Planar geometry helpers shared by the nodes (no ROS imports)."""
import math


def yaw_from_quaternion(x: float, y: float, z: float, w: float) -> float:
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def quaternion_from_yaw(yaw: float):
    return (0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0))


def wrap_angle(a: float) -> float:
    return math.atan2(math.sin(a), math.cos(a))


def distance(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(bx - ax, by - ay)


def path_length(points) -> float:
    pts = list(points)
    return sum(distance(*a, *b) for a, b in zip(pts[:-1], pts[1:]))


def to_local(px: float, py: float, ox: float, oy: float, oyaw: float):
    """Express a world point in a frame located at (ox, oy, oyaw)."""
    dx, dy = px - ox, py - oy
    c, s = math.cos(oyaw), math.sin(oyaw)
    return c * dx + s * dy, -s * dx + c * dy


def to_world(lx: float, ly: float, ox: float, oy: float, oyaw: float):
    c, s = math.cos(oyaw), math.sin(oyaw)
    return ox + c * lx - s * ly, oy + s * lx + c * ly


def scan_to_points(ranges, angle_min, angle_increment, range_min, range_max,
                   mount_x=0.0, mount_y=0.0, mount_yaw=0.0, stride=1):
    """LaserScan ranges -> points in the parent frame of the sensor mount."""
    out = []
    c, s = math.cos(mount_yaw), math.sin(mount_yaw)
    for i in range(0, len(ranges), stride):
        r = ranges[i]
        if not (range_min <= r <= range_max) or math.isinf(r) or math.isnan(r):
            continue
        a = angle_min + i * angle_increment
        lx, ly = r * math.cos(a), r * math.sin(a)
        out.append((mount_x + c * lx - s * ly, mount_y + s * lx + c * ly))
    return out
