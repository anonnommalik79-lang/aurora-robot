import math

from aurora_core.logic.geometry import (path_length, quaternion_from_yaw, scan_to_points, to_local, to_world,
                                        wrap_angle, yaw_from_quaternion)


def test_yaw_roundtrip():
    for yaw in (-3.0, -1.0, 0.0, 0.5, 3.1):
        assert math.isclose(yaw_from_quaternion(*quaternion_from_yaw(yaw)), yaw, abs_tol=1e-9)


def test_wrap_angle():
    assert math.isclose(wrap_angle(3 * math.pi), math.pi, abs_tol=1e-9) or \
        math.isclose(wrap_angle(3 * math.pi), -math.pi, abs_tol=1e-9)
    assert math.isclose(wrap_angle(-0.5), -0.5)


def test_local_world_inverse():
    lx, ly = to_local(3.0, 4.0, 1.0, 1.0, 0.7)
    x, y = to_world(lx, ly, 1.0, 1.0, 0.7)
    assert math.isclose(x, 3.0) and math.isclose(y, 4.0)


def test_path_length():
    assert path_length([(0, 0), (3, 4), (3, 10)]) == 11.0


def test_scan_to_points_mount_and_filtering():
    pts = scan_to_points([1.0, float("inf"), 0.01, 2.0], -math.pi / 2, math.pi / 2, 0.05, 10.0,
                         mount_x=0.5, mount_yaw=math.pi)
    assert len(pts) == 2
    # first ray points to -90 deg in the sensor; mounted backwards it ends at +90 deg in the parent
    assert math.isclose(pts[0][0], 0.5, abs_tol=1e-9) and math.isclose(pts[0][1], 1.0, abs_tol=1e-9)
