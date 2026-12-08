"""Generate every layout-derived artefact of the project.

    python -m tools.worldgen.build            (run from the repository root)

Outputs (all committed, so a ROS build never needs this script):
  aurora_gazebo/models/*         meshes + model.sdf for the world and actors
  aurora_gazebo/worlds/*.sdf     ULTRA and LIGHT worlds
  aurora_navigation/maps/*       occupancy grid that matches the world
  aurora_bringup/config/stations.yaml
  aurora_description/meshes/*    AURORA-01 visual meshes
  dashboard + preview layout.json and preview GLB assets
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image

from . import assets as A
from . import layout as L
from . import robot as R
from . import textures as T
from .floorpaint import paint_floor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "ros2_ws", "src")
GZ = os.path.join(SRC, "aurora_gazebo")
NAV = os.path.join(SRC, "aurora_navigation")
DESC = os.path.join(SRC, "aurora_description")
BRINGUP = os.path.join(SRC, "aurora_bringup")
DASH_WEB = os.path.join(SRC, "aurora_dashboard", "web")
PREVIEW = os.path.join(ROOT, "preview")


def log(msg):
    print(f"[worldgen] {msg}")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(text)


def model_config(name, desc):
    return f"""<?xml version="1.0"?>
<model>
  <name>{name}</name>
  <version>1.0</version>
  <sdf version="1.9">model.sdf</sdf>
  <description>{desc}</description>
</model>
"""


def box_collision(name, center, size):
    return (f'      <collision name="{name}">\n'
            f'        <pose>{center[0]:.3f} {center[1]:.3f} {center[2]:.3f} 0 0 0</pose>\n'
            f'        <geometry><box><size>{size[0]:.3f} {size[1]:.3f} {size[2]:.3f}</size></box></geometry>\n'
            f'      </collision>\n')


def mesh_visual(name, uri, cast_shadows=True, pose="0 0 0 0 0 0"):
    return (f'      <visual name="{name}">\n'
            f'        <pose>{pose}</pose>\n'
            f'        <cast_shadows>{"true" if cast_shadows else "false"}</cast_shadows>\n'
            f'        <geometry><mesh><uri>{uri}</uri></mesh></geometry>\n'
            f'      </visual>\n')


# ============================================================== signage
def make_signs(tex_dir, light):
    os.makedirs(tex_dir, exist_ok=True)
    t = lambda n: os.path.join(tex_dir, n)  # noqa: E731
    from .mesh import Material
    mats, place = {}, {}

    def add(key, path, x, y, z, w, h, yaw, emissive=(0.12, 0.12, 0.12)):
        mats[key] = Material(f"sign_{key}", (1, 1, 1, 1), 0.0, 0.5, emissive=emissive, texture=path)
        place[key] = (x, y, z, w, h, yaw)

    cx, cy = L.CHARGER_PAD
    add("charge", T.sign(t("sign_charge.png"), ["CHARGING STATION"], icon="bolt", accent=(40, 220, 120),
                         sub="ЗАРЯДТАУ СТАНЦИЯСЫ  ·  ЗАРЯДНАЯ СТАНЦИЯ"),
        L.HALL_X[0] + 0.05, cy, 2.6, 2.6, 0.65, 0.0)
    add("inbound", T.sign(t("sign_inbound.png"), ["INBOUND"], sub="ҚАБЫЛДАУ  ·  ПРИЁМКА", accent=(0, 168, 255)),
        L.HALL_X[0] + 0.05, 6.5, 4.8, 2.6, 0.65, 0.0)
    add("qc", T.sign(t("sign_qc.png"), ["QUALITY CONTROL"], sub="САПА БАҚЫЛАУЫ  ·  КОНТРОЛЬ КАЧЕСТВА",
                     accent=(200, 200, 210)),
        L.HALL_X[0] + 0.05, -1.75, 2.6, 2.6, 0.65, 0.0)
    for name, yc in L.AISLES:
        p = T.sign(t(f"sign_aisle{name}.png"), [f"AISLE {name}"], w=512, h=256, accent=(245, 190, 0),
                   sub="ӨТПЕ ЖОЛ  ·  ПРОХОД")
        add(f"aisle{name}_w", p, -7.7, yc, 5.6, 1.5, 0.75, math.pi)
        add(f"aisle{name}_e", p, 5.7, yc, 5.6, 1.5, 0.75, 0.0)
    for d in L.DOORS:
        p = T.sign(t(f"sign_{d.name}.png"), ["DISPATCH"], icon="arrow", sub=f"AUTO DOOR {d.name[-2:].upper()}",
                   accent=(0, 168, 255))
        add(f"{d.name}_w", p, d.x - 0.13, d.y, d.height + 0.75, 1.8, 0.45, math.pi)
    for i, yd in enumerate(L.DISPATCH_DOCKS, start=1):
        add(f"dock{i}", T.big_number(t(f"sign_dock{i}.png"), f"0{i}"), L.HALL_X[1] - 0.05, yd, 4.9, 0.9, 0.9, math.pi)
    add("hazmat", T.sign(t("sign_hazmat.png"), ["HAZMAT · NO ENTRY"], icon="warn", accent=(210, 40, 36),
                         sub="КІРУГЕ ТЫЙЫМ САЛЫНАДЫ  ·  ВХОД ЗАПРЕЩЁН"),
        (L.CAGE[0] + L.CAGE[1]) / 2, L.CAGE[2] - 0.06, 1.7, 2.2, 0.55, -math.pi / 2)
    add("safety", T.sign(t("sign_safety.png"), ["ҚАУІПСІЗДІК — БІРІНШІ ОРЫНДА"], icon="warn", w=2048, h=256,
                         accent=(245, 190, 0), sub="SAFETY FIRST  ·  БЕЗОПАСНОСТЬ ПРЕЖДЕ ВСЕГО"),
        -11.0, L.HALL_Y[0] + 0.05, 3.2, 5.0, 0.62, math.pi / 2)
    add("brand", T.brand_wall(t("brand_wall.png")), -1.0, L.HALL_Y[1] - 0.05, 6.4, 9.0, 2.25, -math.pi / 2,
        emissive=(0.25, 0.25, 0.25))
    add("brand_s", T.brand_wall(t("brand_wall.png")), 11.2, L.HALL_Y[0] + 0.05, 5.4, 6.0, 1.5, math.pi / 2,
        emissive=(0.25, 0.25, 0.25))
    return {"materials": mats, "placements": place}


# ============================================================== world model
def build_warehouse_model(profile):
    light = profile == "light"
    name = f"aurora_warehouse_{profile}"
    mdir = os.path.join(GZ, "models", name)
    mesh_dir = os.path.join(mdir, "meshes")
    tex_dir = os.path.join(mesh_dir, "textures")
    if os.path.isdir(mdir):
        shutil.rmtree(mdir)
    os.makedirs(tex_dir)
    P = A.Palette(tex_dir, light)
    signs = make_signs(tex_dir, light)

    floor_tex = paint_floor(os.path.join(tex_dir, "floor.jpg"), ppm=68.0 if light else 136.0)
    yard_arr = T.concrete(512, 512, seed=4, tint=(70, 72, 76))
    yard_tex = T.save(Image.fromarray(yard_arr.astype(np.uint8)), os.path.join(tex_dir, "yard.jpg"))

    parts = {
        "floor": A.floor(P, floor_tex),
        "yard": A.yard(P, yard_tex),
        "building": A.building(P, light, signs),
        "racks": A.racks(P, light),
        "props": A.props(P, light),
    }
    tris = 0
    for key, mb in parts.items():
        mb.export_obj(os.path.join(mesh_dir, f"{key}.obj"))
        tris += mb.triangle_count
        if not light:
            mb.export_glb(os.path.join(PREVIEW, "assets", f"{key}.glb"))
    log(f"{name}: {tris} triangles")

    vis = ""
    for key in parts:
        vis += mesh_visual(key, f"model://{name}/meshes/{key}.obj", cast_shadows=key not in ("floor", "yard"))
    col = '      <collision name="floor">\n        <geometry><plane><normal>0 0 1</normal><size>120 120</size></plane></geometry>\n      </collision>\n'
    for b in L.static_blocks():
        col += box_collision(b.name, b.center, b.size)
    sdf = f"""<?xml version="1.0"?>
<!-- generated by tools/worldgen/build.py - edit the generator, not this file -->
<sdf version="1.9">
  <model name="{name}">
    <static>true</static>
    <link name="structure">
{vis}{col}    </link>
  </model>
</sdf>
"""
    write(os.path.join(mdir, "model.sdf"), sdf)
    write(os.path.join(mdir, "model.config"), model_config(name, f"AURORA smart warehouse ({profile} profile)"))
    return tris


def build_actor_models():
    cache = os.path.join(ROOT, "tools", "worldgen", "_cache")
    shared = A.Palette(cache, light=False)
    for sub in ("aurora_forklift", "aurora_pallet_cart", "aurora_door"):
        if os.path.isdir(os.path.join(GZ, "models", sub)):
            shutil.rmtree(os.path.join(GZ, "models", sub))

    # ---------------- forklift (differential drive, commanded by world_controller)
    fdir = os.path.join(GZ, "models", "aurora_forklift")
    A.forklift(shared).export_obj(os.path.join(fdir, "meshes", "forklift.obj"))
    A.forklift_wheel(shared, 0.25, 0.2).export_obj(os.path.join(fdir, "meshes", "wheel.obj"))
    A.forklift(shared).export_glb(os.path.join(PREVIEW, "assets", "forklift.glb"))
    wheels = ""
    for side, sy in (("left", 0.45), ("right", -0.45)):
        wheels += f"""
    <link name="wheel_{side}">
      <pose>0 {sy} 0.25 0 0 0</pose>
      <inertial><mass>40</mass><inertia><ixx>0.75</ixx><iyy>1.25</iyy><izz>0.75</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia></inertial>
      <visual name="v"><geometry><mesh><uri>model://aurora_forklift/meshes/wheel.obj</uri></mesh></geometry></visual>
      <collision name="c">
        <pose>0 0 0 1.5708 0 0</pose>
        <geometry><cylinder><radius>0.25</radius><length>0.2</length></cylinder></geometry>
        <surface><friction><ode><mu>1.0</mu><mu2>1.0</mu2></ode></friction></surface>
      </collision>
    </link>
    <joint name="wheel_{side}_joint" type="revolute">
      <parent>chassis</parent><child>wheel_{side}</child>
      <axis><xyz>0 1 0</xyz><limit><lower>-1e16</lower><upper>1e16</upper></limit></axis>
    </joint>"""
    casters = ""
    for k, sy in enumerate((0.35, -0.35)):
        casters += f"""
      <collision name="caster_{k}">
        <pose>-0.9 {sy} 0.15 0 0 0</pose>
        <geometry><sphere><radius>0.15</radius></sphere></geometry>
        <surface><friction><ode><mu>0.0</mu><mu2>0.0</mu2></ode></friction></surface>
      </collision>"""
    write(os.path.join(fdir, "model.sdf"), f"""<?xml version="1.0"?>
<!-- generated by tools/worldgen/build.py -->
<sdf version="1.9">
  <model name="forklift">
    <link name="chassis">
      <inertial>
        <pose>-0.35 0 0.6 0 0 0</pose>
        <mass>900</mass>
        <inertia><ixx>180</ixx><iyy>320</iyy><izz>360</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia>
      </inertial>
      <visual name="body"><geometry><mesh><uri>model://aurora_forklift/meshes/forklift.obj</uri></mesh></geometry></visual>
      <collision name="body"><pose>-0.4 0 0.68 0 0 0</pose><geometry><box><size>1.6 1.05 0.85</size></box></geometry></collision>
      <collision name="guard"><pose>-0.25 0 1.75 0 0 0</pose><geometry><box><size>1.3 1.0 1.05</size></box></geometry></collision>
      <collision name="mast"><pose>0.64 0 1.25 0 0 0</pose><geometry><box><size>0.16 0.8 2.3</size></box></geometry></collision>
      <collision name="load"><pose>1.3 0 0.65 0 0 0</pose><geometry><box><size>1.05 0.95 0.8</size></box></geometry></collision>{casters}
    </link>{wheels}
    <plugin filename="gz-sim-diff-drive-system" name="gz::sim::systems::DiffDrive">
      <left_joint>wheel_left_joint</left_joint>
      <right_joint>wheel_right_joint</right_joint>
      <wheel_separation>0.9</wheel_separation>
      <wheel_radius>0.25</wheel_radius>
      <max_linear_acceleration>0.6</max_linear_acceleration>
      <max_angular_acceleration>0.8</max_angular_acceleration>
      <topic>/model/forklift/cmd_vel</topic>
      <odom_topic>/model/forklift/odometry</odom_topic>
      <tf_topic>/model/forklift/tf</tf_topic>
      <frame_id>forklift_odom</frame_id>
      <child_frame_id>forklift</child_frame_id>
      <odom_publisher_frequency>20</odom_publisher_frequency>
    </plugin>
    <plugin filename="gz-sim-pose-publisher-system" name="gz::sim::systems::PosePublisher">
      <publish_link_pose>false</publish_link_pose>
      <publish_model_pose>true</publish_model_pose>
      <use_pose_vector_msg>false</use_pose_vector_msg>
      <update_frequency>10</update_frequency>
    </plugin>
  </model>
</sdf>
""")
    write(os.path.join(fdir, "model.config"), model_config("aurora_forklift", "Counterbalance forklift (dynamic obstacle)"))

    # ---------------- pallet cart (teleported into the robot path in scenario B)
    cdir = os.path.join(GZ, "models", "aurora_pallet_cart")
    cart = A.pallet_cart(shared)
    cart.export_obj(os.path.join(cdir, "meshes", "pallet_cart.obj"))
    cart.export_glb(os.path.join(PREVIEW, "assets", "pallet_cart.glb"))
    write(os.path.join(cdir, "model.sdf"), """<?xml version="1.0"?>
<!-- generated by tools/worldgen/build.py -->
<sdf version="1.9">
  <model name="pallet_cart">
    <link name="cart">
      <inertial><pose>0 0 0.5 0 0 0</pose><mass>140</mass>
        <inertia><ixx>22</ixx><iyy>30</iyy><izz>26</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia></inertial>
      <visual name="v"><geometry><mesh><uri>model://aurora_pallet_cart/meshes/pallet_cart.obj</uri></mesh></geometry></visual>
      <collision name="c"><pose>0 0 0.56 0 0 0</pose><geometry><box><size>1.24 0.82 1.1</size></box></geometry>
        <surface><friction><ode><mu>0.8</mu><mu2>0.8</mu2></ode></friction></surface></collision>
    </link>
  </model>
</sdf>
""")
    write(os.path.join(cdir, "model.config"), model_config("aurora_pallet_cart", "Pallet cart with boxes"))

    # ---------------- sliding door leaf mesh
    ddir = os.path.join(GZ, "models", "aurora_door")
    leaf = A.door_leaf(shared, 1.02, 2.9)
    leaf.export_obj(os.path.join(ddir, "meshes", "leaf.obj"))
    leaf.export_glb(os.path.join(PREVIEW, "assets", "door_leaf.glb"))
    write(os.path.join(ddir, "model.config"), model_config("aurora_door", "Automatic sliding door leaf mesh"))
    write(os.path.join(ddir, "model.sdf"), """<?xml version="1.0"?>
<sdf version="1.9"><model name="aurora_door_mesh"><static>true</static><link name="l">
  <visual name="v"><geometry><mesh><uri>model://aurora_door/meshes/leaf.obj</uri></mesh></geometry></visual>
</link></model></sdf>
""")
    shutil.rmtree(cache, ignore_errors=True)


def door_sdf(d: L.Door) -> str:
    """Two leaves on the dispatch side of the partition, sliding apart along Y."""
    x = d.x + L.PARTITION_T / 2 + 0.04
    leaves = ""
    for side, sgn in (("left", 1), ("right", -1)):
        leaves += f"""
    <link name="leaf_{side}">
      <pose>0 {sgn * d.width / 4:.3f} 0.01 0 0 0</pose>
      <inertial><pose>0 0 1.45 0 0 0</pose><mass>35</mass>
        <inertia><ixx>27</ixx><iyy>25</iyy><izz>3</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia></inertial>
      <visual name="v"><geometry><mesh><uri>model://aurora_door/meshes/leaf.obj</uri></mesh></geometry></visual>
      <collision name="c"><pose>0 0 1.45 0 0 0</pose><geometry><box><size>0.05 {d.width / 2:.3f} 2.9</size></box></geometry></collision>
    </link>
    <joint name="slide_{side}" type="prismatic">
      <parent>frame</parent><child>leaf_{side}</child>
      <axis><xyz>0 {sgn} 0</xyz><limit><lower>0</lower><upper>{d.width / 2 - 0.02:.3f}</upper><effort>2000</effort><velocity>1.0</velocity></limit>
        <dynamics><damping>40</damping></dynamics></axis>
    </joint>
    <plugin filename="gz-sim-joint-position-controller-system" name="gz::sim::systems::JointPositionController">
      <joint_name>slide_{side}</joint_name>
      <topic>/aurora/{d.name}/cmd</topic>
      <use_velocity_commands>true</use_velocity_commands>
      <p_gain>3.0</p_gain><i_gain>0</i_gain><d_gain>0</d_gain>
      <cmd_max>0.9</cmd_max><cmd_min>-0.9</cmd_min>
    </plugin>"""
    return f"""
    <model name="{d.name}">
      <pose>{x:.3f} {d.y:.3f} 0 0 0 0</pose>
      <link name="frame"><inertial><mass>1</mass></inertial></link>
      <joint name="anchor" type="fixed"><parent>world</parent><child>frame</child></joint>{leaves}
    </model>"""


GUI = """
    <gui fullscreen="false">
      <plugin filename="MinimalScene" name="3D View">
        <gz-gui><title>3D View</title><property type="bool" key="showTitleBar">false</property>
          <property type="string" key="state">docked</property></gz-gui>
        <engine>ogre2</engine>
        <scene>scene</scene>
        <ambient_light>0.4 0.4 0.4</ambient_light>
        <background_color>0.62 0.72 0.82</background_color>
        <camera_pose>-21 -17 14 0 0.5 0.68</camera_pose>
        <camera_clip><near>0.1</near><far>300</far></camera_clip>
      </plugin>
      <plugin filename="GzSceneManager" name="Scene Manager">
        <gz-gui><property key="resizable" type="bool">false</property><property key="width" type="double">5</property>
          <property key="height" type="double">5</property><property key="state" type="string">floating</property>
          <property key="showTitleBar" type="bool">false</property></gz-gui>
      </plugin>
      <plugin filename="InteractiveViewControl" name="Interactive view control">
        <gz-gui><property key="resizable" type="bool">false</property><property key="width" type="double">5</property>
          <property key="height" type="double">5</property><property key="state" type="string">floating</property>
          <property key="showTitleBar" type="bool">false</property></gz-gui>
      </plugin>
      <plugin filename="CameraTracking" name="Camera Tracking">
        <gz-gui><property key="resizable" type="bool">false</property><property key="width" type="double">5</property>
          <property key="height" type="double">5</property><property key="state" type="string">floating</property>
          <property key="showTitleBar" type="bool">false</property></gz-gui>
      </plugin>
      <plugin filename="WorldControl" name="World control">
        <gz-gui><title>World control</title><property type="bool" key="showTitleBar">false</property>
          <property type="bool" key="resizable">false</property><property type="double" key="height">72</property>
          <property type="double" key="width">121</property><property type="double" key="z">1</property>
          <property type="string" key="state">floating</property>
          <anchors target="3D View"><line own="left" target="left"/><line own="bottom" target="bottom"/></anchors></gz-gui>
        <play_pause>true</play_pause><step>true</step><start_paused>false</start_paused>
      </plugin>
      <plugin filename="WorldStats" name="World stats">
        <gz-gui><title>World stats</title><property type="bool" key="showTitleBar">false</property>
          <property type="bool" key="resizable">false</property><property type="double" key="height">110</property>
          <property type="double" key="width">290</property><property type="double" key="z">1</property>
          <property type="string" key="state">floating</property>
          <anchors target="3D View"><line own="right" target="right"/><line own="bottom" target="bottom"/></anchors></gz-gui>
        <sim_time>true</sim_time><real_time>true</real_time><real_time_factor>true</real_time_factor><iterations>false</iterations>
      </plugin>
    </gui>"""


def build_world(profile):
    light = profile == "light"
    lights = ""
    sun_shadow = "false" if light else "true"
    lights += f"""
    <light type="directional" name="sun">
      <cast_shadows>{sun_shadow}</cast_shadows>
      <pose>0 0 40 0 0 0</pose>
      <diffuse>0.95 0.92 0.86 1</diffuse>
      <specular>0.35 0.35 0.35 1</specular>
      <direction>-0.38 0.22 -0.9</direction>
      <intensity>{0.9 if light else 1.15}</intensity>
    </light>"""
    grid = [(x, y) for x in L.LIGHT_X for y in L.LIGHT_Y]
    if light:
        grid = [(-7.5, -2.0), (2.5, 3.0), (12.5, -2.0)]
    else:
        grid = [(x, y) for (x, y) in grid if (L.LIGHT_X.index(x) + L.LIGHT_Y.index(y)) % 2 == 0]
    for i, (x, y) in enumerate(grid):
        lights += f"""
    <light type="spot" name="highbay_{i}">
      <cast_shadows>false</cast_shadows>
      <pose>{x} {y} 6.8 0 0 0</pose>
      <diffuse>1.0 0.97 0.9 1</diffuse>
      <specular>0.25 0.25 0.25 1</specular>
      <direction>0 0 -1</direction>
      <attenuation><range>{16 if light else 13}</range><constant>0.35</constant><linear>0.02</linear><quadratic>0.004</quadratic></attenuation>
      <spot><inner_angle>0.9</inner_angle><outer_angle>1.4</outer_angle><falloff>0.8</falloff></spot>
      <intensity>{1.6 if light else 1.1}</intensity>
    </light>"""
    doors = "".join(door_sdf(d) for d in L.DOORS)
    fx, fy, fyaw = L.FORKLIFT_START
    ox, oy = L.OBSTACLE_PARK
    sdf = f"""<?xml version="1.0"?>
<!-- generated by tools/worldgen/build.py ({profile.upper()} profile) - edit the generator, not this file -->
<sdf version="1.9">
  <world name="warehouse">
    <physics name="4ms" type="ignored">
      <max_step_size>0.004</max_step_size>
      <real_time_factor>1.0</real_time_factor>
      <real_time_update_rate>250</real_time_update_rate>
    </physics>
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>
    <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>
{GUI}
    <gravity>0 0 -9.81</gravity>
    <scene>
      <ambient>{"0.55 0.56 0.58 1" if light else "0.42 0.44 0.47 1"}</ambient>
      <background>0.62 0.72 0.82 1</background>
      <shadows>{"false" if light else "true"}</shadows>
      <grid>false</grid>
    </scene>
{lights}
    <include>
      <uri>model://aurora_warehouse_{profile}</uri>
      <name>warehouse</name>
      <pose>0 0 0 0 0 0</pose>
    </include>
{doors}
    <include>
      <uri>model://aurora_forklift</uri>
      <name>forklift</name>
      <pose>{fx} {fy} 0.01 0 0 {fyaw:.4f}</pose>
    </include>
    <include>
      <uri>model://aurora_pallet_cart</uri>
      <name>pallet_cart</name>
      <pose>{ox} {oy} 0.01 0 0 0</pose>
    </include>
  </world>
</sdf>
"""
    write(os.path.join(GZ, "worlds", f"warehouse_{profile}.sdf"), sdf)


# ============================================================== map
def build_map():
    res = L.MAP_RESOLUTION
    ox, oy = L.MAP_ORIGIN
    w = int(round(L.MAP_SIZE[0] / res))
    h = int(round(L.MAP_SIZE[1] / res))
    grid = np.full((h, w), 205, np.uint8)            # unknown outside the building

    def fill(x0, x1, y0, y1, value):
        c0 = int(math.floor((x0 - ox) / res))
        c1 = int(math.ceil((x1 - ox) / res))
        r0 = int(math.floor((y0 - oy) / res))
        r1 = int(math.ceil((y1 - oy) / res))
        c0, c1 = max(0, c0), min(w, c1)
        r0, r1 = max(0, r0), min(h, r1)
        grid[h - r1:h - r0, c0:c1] = value

    fill(L.HALL_X[0], L.HALL_X[1], L.HALL_Y[0], L.HALL_Y[1], 254)
    for b in L.static_blocks():
        fill(b.x0, b.x1, b.y0, b.y1, 0)
    os.makedirs(os.path.join(NAV, "maps"), exist_ok=True)
    Image.fromarray(grid, "L").save(os.path.join(NAV, "maps", "warehouse.pgm"))
    write(os.path.join(NAV, "maps", "warehouse.yaml"), f"""image: warehouse.pgm
mode: trinary
resolution: {res}
origin: [{ox}, {oy}, 0.0]
negate: 0
occupied_thresh: 0.65
free_thresh: 0.25
""")
    log(f"map {w}x{h} @ {res} m")


# ============================================================== stations / layout json
def build_stations():
    lines = ["# generated by tools/worldgen/build.py from tools/worldgen/layout.py",
             "/**:", "  ros__parameters:", "    stations:",
             "      names: [" + ", ".join(f'"{s.name}"' for s in L.STATIONS) + "]"]
    for s in L.STATIONS:
        lines.append(f"      {s.name}:")
        lines.append(f"        pose: [{s.x:.3f}, {s.y:.3f}, {s.yaw:.4f}]")
        lines.append(f'        kind: "{s.kind}"')
        lines.append(f'        label: "{s.label}"')
    write(os.path.join(BRINGUP, "config", "stations.yaml"), "\n".join(lines) + "\n")


def build_layout_json():
    data = {
        "hall": {"x": L.HALL_X, "y": L.HALL_Y, "wall_height": L.WALL_H},
        "stations": [s.__dict__ for s in L.STATIONS],
        "doors": [d.__dict__ for d in L.DOORS],
        "blocks": [{"name": b.name, "x0": b.x0, "x1": b.x1, "y0": b.y0, "y1": b.y1, "h": b.z1} for b in L.static_blocks()],
        "zones": [
            {"name": "INBOUND", "x0": -15.0, "x1": -10.0, "y0": 3.0, "y1": 10.0, "color": "#1fa8ff"},
            {"name": "CHARGING", "x0": L.CHARGER_PAD[0] - 1.1, "x1": L.CHARGER_PAD[0] + 0.95,
             "y0": L.CHARGER_PAD[1] - 0.95, "y1": L.CHARGER_PAD[1] + 0.95, "color": "#2fd27c"},
            {"name": "DISPATCH", "x0": L.PARTITION_X, "x1": 15.0, "y0": -10.0, "y1": 10.0, "color": "#f0b400"},
            {"name": "HAZMAT", "x0": L.CAGE[0], "x1": L.CAGE[1], "y0": L.CAGE[2], "y1": L.CAGE[3], "color": "#ff4d4f"},
        ],
        "aisles": [{"name": n, "y": y} for n, y in L.AISLES],
        "forklift_route": L.FORKLIFT_ROUTE,
        "robot_start": L.ROBOT_START,
    }
    text = json.dumps(data, indent=1)
    write(os.path.join(DASH_WEB, "layout.json"), text)
    write(os.path.join(PREVIEW, "assets", "layout.json"), text)


# ============================================================== robot
def build_robot():
    mesh_dir = os.path.join(DESC, "meshes")
    tex_dir = os.path.join(mesh_dir, "textures")
    M = R.materials(tex_dir)
    for key, mb in (("aurora_body", R.body(M)), ("aurora_wheel", R.wheel(M)),
                    ("aurora_lidar", R.lidar(M)), ("aurora_camera", R.camera(M))):
        mb.export_obj(os.path.join(mesh_dir, f"{key}.obj"))
        mb.export_glb(os.path.join(PREVIEW, "assets", f"{key}.glb"))
        log(f"{key}: {mb.triangle_count} triangles")


def main(argv):
    only = set(argv[1:])
    if not only or "robot" in only:
        build_robot()
    if not only or "world" in only:
        for profile in ("ultra", "light"):
            build_warehouse_model(profile)
            build_world(profile)
        build_actor_models()
    if not only or "map" in only:
        build_map()
        build_stations()
        build_layout_json()
    log("done")


if __name__ == "__main__":
    main(sys.argv)
