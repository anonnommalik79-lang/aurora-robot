"""Static checks of the robot description (runs with colcon test)."""
import os
import subprocess
import xml.etree.ElementTree as ET

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
XACRO = os.path.join(HERE, "..", "urdf", "aurora.urdf.xacro")


def _expand(*args):
    try:
        out = subprocess.run(["xacro", XACRO, *args], check=True, capture_output=True, text=True).stdout
    except FileNotFoundError:
        pytest.skip("xacro not installed")
    return ET.fromstring(out)


def test_single_root_and_connected_tree():
    robot = _expand("sim:=false")
    links = {link.get("name") for link in robot.findall("link")}
    children = {j.find("child").get("link") for j in robot.findall("joint")}
    parents = {j.find("parent").get("link") for j in robot.findall("joint")}
    roots = links - children
    assert roots == {"base_footprint"}
    assert parents <= links and children <= links


def test_required_frames_exist():
    names = {link.get("name") for link in _expand("sim:=false").findall("link")}
    for frame in ("base_link", "lidar_link", "camera_link", "camera_optical_frame",
                  "imu_link", "tof_front_link", "tof_rear_link",
                  "wheel_left_link", "wheel_right_link"):
        assert frame in names


def test_masses_are_positive():
    robot = _expand("sim:=false")
    total = 0.0
    for inertial in robot.iter("inertial"):
        m = float(inertial.find("mass").get("value"))
        assert m > 0
        total += m
        tensor = inertial.find("inertia")
        for key in ("ixx", "iyy", "izz"):
            assert float(tensor.get(key)) > 0
    assert 35.0 < total < 60.0


def test_sim_sensors_present():
    robot = _expand("sim:=true", "camera:=true")
    sensors = {s.get("name") for s in robot.iter("sensor")}
    assert {"lidar", "tof_front", "tof_rear", "imu", "front_camera"} <= sensors


def test_light_profile_drops_camera():
    robot = _expand("sim:=true", "camera:=false")
    assert "front_camera" not in {s.get("name") for s in robot.iter("sensor")}
