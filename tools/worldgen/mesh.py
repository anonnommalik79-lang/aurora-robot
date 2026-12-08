"""Small procedural mesh toolkit used to build the warehouse assets.

Geometry is accumulated per material and exported either as Wavefront OBJ
(+MTL, consumed by Gazebo) or as binary glTF (consumed by the browser preview).
All coordinates are metres, Z up, matching ROS REP-103.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import struct
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Material:
    name: str
    color: tuple = (0.8, 0.8, 0.8, 1.0)
    metallic: float = 0.0
    roughness: float = 0.7
    emissive: tuple = (0.0, 0.0, 0.0)
    texture: str | None = None          # path to a PNG/JPG on disk
    double_sided: bool = False


@dataclass
class _Part:
    positions: list = field(default_factory=list)
    normals: list = field(default_factory=list)
    uvs: list = field(default_factory=list)
    indices: list = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.positions)


def translate(x=0.0, y=0.0, z=0.0) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def rot_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c
    return m


def rot_x(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    return m


def rot_y(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


class MeshBuilder:
    def __init__(self, name: str):
        self.name = name
        self.materials: dict[str, Material] = {}
        self.parts: dict[str, _Part] = {}

    # ------------------------------------------------------------------ utils
    def _part(self, mat: Material) -> _Part:
        if mat.name not in self.materials:
            self.materials[mat.name] = mat
            self.parts[mat.name] = _Part()
        return self.parts[mat.name]

    def _emit(self, mat, verts, norms, uvs, tris, xf):
        part = self._part(mat)
        base = part.count
        v = np.asarray(verts, dtype=float)
        n = np.asarray(norms, dtype=float)
        if xf is not None:
            v = (xf[:3, :3] @ v.T).T + xf[:3, 3]
            n = (xf[:3, :3] @ n.T).T
            n /= np.linalg.norm(n, axis=1, keepdims=True)
        part.positions.extend(v.tolist())
        part.normals.extend(n.tolist())
        part.uvs.extend(uvs)
        part.indices.extend([base + i for t in tris for i in t])

    @property
    def triangle_count(self) -> int:
        return sum(len(p.indices) // 3 for p in self.parts.values())

    # ------------------------------------------------------------- primitives
    def quad(self, mat, corners, uv=((0, 0), (1, 0), (1, 1), (0, 1)), xf=None):
        """corners: four points counter-clockwise seen from the front."""
        c = np.asarray(corners, dtype=float)
        nrm = np.cross(c[1] - c[0], c[2] - c[0])
        nrm /= np.linalg.norm(nrm)
        self._emit(mat, c, [nrm] * 4, list(uv), [(0, 1, 2), (0, 2, 3)], xf)

    def box(self, mat, center, size, xf=None, uv_mode="world", uv_scale=1.0,
            faces="xXyYzZ"):
        """Axis aligned box.  faces selects which sides to emit
        (x=-X, X=+X, y=-Y, Y=+Y, z=bottom, Z=top)."""
        cx, cy, cz = center
        sx, sy, sz = (s / 2.0 for s in size)
        x0, x1, y0, y1, z0, z1 = cx - sx, cx + sx, cy - sy, cy + sy, cz - sz, cz + sz
        defs = {
            "X": ([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], size[1], size[2]),
            "x": ([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], size[1], size[2]),
            "Y": ([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], size[0], size[2]),
            "y": ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], size[0], size[2]),
            "Z": ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], size[0], size[1]),
            "z": ([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], size[0], size[1]),
        }
        for f in faces:
            corners, w, h = defs[f]
            if uv_mode == "unit":
                uv = ((0, 0), (1, 0), (1, 1), (0, 1))
            else:
                u, v = w * uv_scale, h * uv_scale
                uv = ((0, 0), (u, 0), (u, v), (0, v))
            self.quad(mat, corners, uv, xf)

    def cylinder(self, mat, center, radius, height, segments=16, xf=None,
                 caps=True, axis="z", uv_scale=1.0):
        """Cylinder centred on center, aligned to the given axis."""
        local = np.eye(4)
        if axis == "x":
            local = rot_y(math.pi / 2)
        elif axis == "y":
            local = rot_x(-math.pi / 2)
        m = translate(*center) @ local
        if xf is not None:
            m = xf @ m
        h = height / 2.0
        verts, norms, uvs, tris = [], [], [], []
        circ = 2 * math.pi * radius
        for i in range(segments + 1):
            a = 2 * math.pi * i / segments
            c, s = math.cos(a), math.sin(a)
            u = circ * i / segments * uv_scale
            verts += [(radius * c, radius * s, -h), (radius * c, radius * s, h)]
            norms += [(c, s, 0), (c, s, 0)]
            uvs += [(u, 0), (u, height * uv_scale)]
        for i in range(segments):
            a, b = 2 * i, 2 * i + 2
            tris += [(a, b, b + 1), (a, b + 1, a + 1)]
        self._emit(mat, verts, norms, uvs, tris, m)
        if caps:
            for zsign in (-1, 1):
                verts, norms, uvs, tris = [(0, 0, zsign * h)], [(0, 0, zsign)], [(0.5, 0.5)], []
                for i in range(segments):
                    a = 2 * math.pi * i / segments
                    verts.append((radius * math.cos(a), radius * math.sin(a), zsign * h))
                    norms.append((0, 0, zsign))
                    uvs.append((0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a)))
                for i in range(segments):
                    j = 1 + (i + 1) % segments
                    tris.append((0, 1 + i, j) if zsign > 0 else (0, j, 1 + i))
                self._emit(mat, verts, norms, uvs, tris, m)

    def merge(self, other: "MeshBuilder", xf=None):
        for name, part in other.parts.items():
            mat = other.materials[name]
            tris = [tuple(part.indices[i:i + 3]) for i in range(0, len(part.indices), 3)]
            self._emit(mat, part.positions, part.normals, part.uvs, tris, xf)

    # ---------------------------------------------------------------- exports
    def export_obj(self, obj_path: str, texture_subdir: str = "textures"):
        """Write name.obj + name.mtl and copy textures next to them."""
        out_dir = os.path.dirname(obj_path)
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(obj_path))[0]
        mtl_name = stem + ".mtl"
        tex_dir = os.path.join(out_dir, texture_subdir)
        lines = [f"# {self.name}", f"mtllib {mtl_name}"]
        mtl = []
        v_off = 1
        for name, part in self.parts.items():
            mat = self.materials[name]
            lines.append(f"o {name}")
            lines += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in part.positions]
            lines += [f"vt {u:.4f} {v:.4f}" for u, v in part.uvs]
            lines += [f"vn {x:.4f} {y:.4f} {z:.4f}" for x, y, z in part.normals]
            lines.append(f"usemtl {name}")
            idx = part.indices
            for i in range(0, len(idx), 3):
                a, b, c = (j + v_off for j in idx[i:i + 3])
                lines.append(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}")
            v_off += part.count
            r, g, b, _ = mat.color
            mtl += [f"newmtl {name}",
                    f"Ka {r * 0.6:.3f} {g * 0.6:.3f} {b * 0.6:.3f}",
                    f"Kd {r:.3f} {g:.3f} {b:.3f}",
                    f"Ks {0.04 + 0.4 * mat.metallic:.3f} {0.04 + 0.4 * mat.metallic:.3f} {0.04 + 0.4 * mat.metallic:.3f}",
                    f"Ke {mat.emissive[0]:.3f} {mat.emissive[1]:.3f} {mat.emissive[2]:.3f}",
                    f"Ns {max(2.0, (1.0 - mat.roughness) * 200):.1f}",
                    f"Pr {mat.roughness:.3f}",
                    f"Pm {mat.metallic:.3f}",
                    "d 1.0",
                    "illum 2"]
            if mat.texture:
                os.makedirs(tex_dir, exist_ok=True)
                tex_name = os.path.basename(mat.texture)
                dst = os.path.join(tex_dir, tex_name)
                if os.path.abspath(mat.texture) != os.path.abspath(dst):
                    shutil.copyfile(mat.texture, dst)
                mtl.append(f"map_Kd {texture_subdir}/{tex_name}")
            mtl.append("")
        with open(obj_path, "w", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(out_dir, mtl_name), "w", newline="\n") as f:
            f.write("\n".join(mtl) + "\n")

    def export_glb(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        blob = bytearray()
        views, accessors, primitives, materials = [], [], [], []
        images, textures = [], []
        image_index: dict[str, int] = {}

        def add_view(data: bytes, target=None) -> int:
            while len(blob) % 4:
                blob.append(0)
            view = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
            if target:
                view["target"] = target
            blob.extend(data)
            views.append(view)
            return len(views) - 1

        for name, part in self.parts.items():
            if not part.indices:
                continue
            mat = self.materials[name]
            pos = np.asarray(part.positions, dtype=np.float32)
            nrm = np.asarray(part.normals, dtype=np.float32)
            uv = np.asarray(part.uvs, dtype=np.float32)
            uv[:, 1] = 1.0 - uv[:, 1]           # glTF uses a top-left UV origin
            idx = np.asarray(part.indices, dtype=np.uint32)
            acc = {}
            for key, arr, kind in (("POSITION", pos, "VEC3"), ("NORMAL", nrm, "VEC3"),
                                   ("TEXCOORD_0", uv, "VEC2")):
                v = add_view(arr.tobytes(), 34962)
                a = {"bufferView": v, "componentType": 5126, "count": len(arr), "type": kind}
                if key == "POSITION":
                    a["min"] = pos.min(axis=0).tolist()
                    a["max"] = pos.max(axis=0).tolist()
                accessors.append(a)
                acc[key] = len(accessors) - 1
            v = add_view(idx.tobytes(), 34963)
            accessors.append({"bufferView": v, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
            m = {
                "name": name,
                "pbrMetallicRoughness": {
                    "baseColorFactor": list(mat.color),
                    "metallicFactor": mat.metallic,
                    "roughnessFactor": mat.roughness,
                },
                "doubleSided": mat.double_sided,
            }
            if any(mat.emissive):
                m["emissiveFactor"] = list(mat.emissive)
            if mat.texture:
                if mat.texture not in image_index:
                    with open(mat.texture, "rb") as f:
                        data = f.read()
                    mime = "image/png" if mat.texture.lower().endswith(".png") else "image/jpeg"
                    images.append({"bufferView": add_view(data), "mimeType": mime})
                    textures.append({"source": len(images) - 1, "sampler": 0})
                    image_index[mat.texture] = len(textures) - 1
                m["pbrMetallicRoughness"]["baseColorTexture"] = {"index": image_index[mat.texture]}
            materials.append(m)
            primitives.append({"attributes": acc, "indices": len(accessors) - 1,
                               "material": len(materials) - 1})

        gltf = {
            "asset": {"version": "2.0", "generator": "aurora-worldgen"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            # Geometry is authored Z-up; the root node rotates it into glTF's Y-up frame.
            "nodes": [{"name": self.name, "mesh": 0, "rotation": [-0.7071068, 0, 0, 0.7071068]}],
            "meshes": [{"name": self.name, "primitives": primitives}],
            "materials": materials,
            "accessors": accessors,
            "bufferViews": views,
            "buffers": [{"byteLength": len(blob)}],
        }
        if images:
            gltf["images"] = images
            gltf["textures"] = textures
            gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
        js = json.dumps(gltf, separators=(",", ":")).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        while len(blob) % 4:
            blob.append(0)
        total = 12 + 8 + len(js) + 8 + len(blob)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, total))
            f.write(struct.pack("<I4s", len(js), b"JSON"))
            f.write(js)
            f.write(struct.pack("<I4s", len(blob), b"BIN\x00"))
            f.write(bytes(blob))
