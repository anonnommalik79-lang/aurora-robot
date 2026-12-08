"""Configuration consistency: stations vs. map, YAML syntax."""
import os

import yaml
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, "..", ".."))


def _load(path):
    with open(path) as f:
        return yaml.safe_load(f)


def test_all_yaml_parses():
    for pkg, rel in (("aurora_bringup", "config/aurora.yaml"), ("aurora_bringup", "config/stations.yaml"),
                     ("aurora_navigation", "config/nav2_params.yaml"), ("aurora_gazebo", "config/bridge.yaml")):
        assert _load(os.path.join(SRC, pkg, rel)) is not None


def _map():
    meta = _load(os.path.join(SRC, "aurora_navigation", "maps", "warehouse.yaml"))
    img = Image.open(os.path.join(SRC, "aurora_navigation", "maps", meta["image"]))
    return meta, img


def _cell(meta, img, x, y):
    c = int((x - meta["origin"][0]) / meta["resolution"])
    r = img.height - 1 - int((y - meta["origin"][1]) / meta["resolution"])
    return img.getpixel((c, r))


def test_stations_are_on_free_cells_with_clearance():
    meta, img = _map()
    st = _load(os.path.join(SRC, "aurora_bringup", "config", "stations.yaml"))["/**"]["ros__parameters"]["stations"]
    for name in st["names"]:
        x, y, _ = st[name]["pose"]
        # robot footprint corners must be free as well
        for dx in (-0.39, 0.39):
            for dy in (-0.29, 0.29):
                assert _cell(meta, img, x + dx, y + dy) == 254, f"{name} footprint not free"


def test_initial_pose_matches_dock():
    nav = _load(os.path.join(SRC, "aurora_navigation", "config", "nav2_params.yaml"))
    st = _load(os.path.join(SRC, "aurora_bringup", "config", "stations.yaml"))["/**"]["ros__parameters"]["stations"]
    ip = nav["amcl"]["ros__parameters"]["initial_pose"]
    dock = st["HOME_DOCK"]["pose"]
    assert abs(ip["x"] - dock[0]) < 0.01 and abs(ip["y"] - dock[1]) < 0.01
