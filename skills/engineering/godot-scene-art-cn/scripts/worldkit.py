"""PyVerse offline modelling primitives, indexed vertex colours and Godot scene writer.

All geometry is in metres, with +Y up, +Z towards the viewer and rotations in degrees.
Face normals use the right-hand rule. Indices reverse for Godot's clockwise front faces.
"""

import re
import struct
from array import array
from functools import lru_cache
from math import cos, hypot, pi, radians, sin, tau


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, f):
    return (a[0] * f, a[1] * f, a[2] * f)


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def norm(a):
    l = hypot(*a)
    return (0.0, 0.0, 0.0) if l < 1e-8 else mul(a, 1 / l)


@lru_cache(None)
def rgb(c):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(x + x for x in c)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        raise ValueError(f"Invalid RGB: {c}")
    return tuple(int(c[i : i + 2], 16) / 255.0 for i in (0, 2, 4)) + (1.0,)


def shade(c, k):
    return "#" + "".join(
        f"{max(0, min(255, round(x * k * 255))):02x}" for x in rgb(c)[:3]
    )


def rotator(pos, yaw=0, rx=0, rz=0):
    x, y, z = pos
    a, b, c = map(radians, (yaw, rx, rz))
    ca, sa, cb, sb, cc, sc = cos(a), sin(a), cos(b), sin(b), cos(c), sin(c)

    def rot(p):
        u, v, w = p
        u, v = u * cc - v * sc, v * cc + u * sc
        v, w = v * cb - w * sb, w * cb + v * sb
        return (x + u * ca + w * sa, y + v, z + w * ca - u * sa)

    return rot


class Mesh:
    """One reusable mesh. Deduplicate shared vertices without smoothing hard edges."""

    def __init__(self):
        self.v = array("f")
        self.n = array("f")
        self.c = array("f")
        self.i = array("i")
        self.cache = {}

    def _face(self, pts, col):
        a, b, c = pts[:3]
        n = norm(cross(sub(b, a), sub(c, a)))
        if n == (0.0, 0.0, 0.0):
            return
        ind = []
        if isinstance(col, str):
            col = [col] * len(pts)
        if len(col) != len(pts):
            raise ValueError("Expected a colour for every vertex")
        for p, k in zip(pts, col):
            key = (tuple(p), n, k)
            i = self.cache.get(key)
            if i is None:
                i = len(self.cache)
                self.cache[key] = i
                self.v.extend(p)
                self.n.extend(n)
                self.c.extend(rgb(k))
            ind.append(i)
        for j in range(1, len(ind) - 1):
            self.i.extend((ind[0], ind[j + 1], ind[j]))

    def tri(self, a, b, c, color):
        self._face((a, b, c), color)

    def quad(self, a, b, c, d, color):
        self._face((a, b, c, d), color)

    def box(self, pos, size, color, bevel=0, yaw=0, rx=0, rz=0):
        x, y, z = [f * 0.5 for f in size]
        t = rotator(pos, yaw, rx, rz)
        b = min(bevel, min(x, y, z) * 0.96)
        if b <= 0:
            a, d, e, f, g, h, i, j = [
                t(p)
                for p in [
                    (-x, -y, -z),
                    (-x, -y, z),
                    (-x, y, z),
                    (-x, y, -z),
                    (x, -y, -z),
                    (x, -y, z),
                    (x, y, z),
                    (x, y, -z),
                ]
            ]
            for q in (
                (a, d, e, f),
                (g, j, i, h),
                (a, g, h, d),
                (f, e, i, j),
                (a, f, j, g),
                (d, h, i, e),
            ):
                self._face(q, color)
            return
        # Chamfered solid with independent corner facets
        P = {}
        for u in [-1, 1]:
            for v in [-1, 1]:
                for w in [-1, 1]:
                    P[u, v, w] = [
                        t(
                            (
                                u * (x if l == 0 else x - b),
                                v * (y if l == 1 else y - b),
                                w * (z if l == 2 else z - b),
                            )
                        )
                        for l in range(3)
                    ]
                    face = P[u, v, w]
                    self._face(face if u * v * w > 0 else face[::-1], color)
        for axis in range(3):

            def p(a, b, c, k=0, axis=axis):
                return P[tuple([a, b, c][(d - axis) % 3] for d in range(3))][
                    (k + axis) % 3
                ]

            for u in [-1, 1]:
                self._face([p(u, -u, -1), p(u, u, -1), p(u, u, 1), p(u, -u, 1)], color)
                for v in [-1, 1]:
                    self._face(
                        [
                            p(u, v, -u * v),
                            p(u, v, -u * v, 1),
                            p(u, v, u * v, 1),
                            p(u, v, u * v),
                        ],
                        color,
                    )

    def cyl(self, pos, r, h, color, n=12, top=None, rx=0, rz=0, yaw=0):
        t = rotator(pos, yaw, rx, rz)
        self._frustum(
            t((0, -h / 2, 0)),
            t((0, h / 2, 0)),
            sub(t((1, 0, 0)), pos),
            sub(t((0, 0, 1)), pos),
            r,
            color,
            n,
            top,
        )

    def _frustum(self, a, b, x, z, r, color, n, top):
        top = r if top is None else top
        vec = [
            add(mul(x, cos(tau * j / n)), mul(z, sin(tau * j / n))) for j in range(n)
        ]
        bot = [add(a, mul(d, r)) for d in vec]
        cap = [add(b, mul(d, top)) for d in vec]
        if r:
            self._face(bot, color)
        if top:
            self._face(cap[::-1], color)
        for j in range(n):
            if not top:
                self.tri(bot[j - 1], cap[j], bot[j], color)
            elif not r:
                self.tri(bot[j - 1], cap[j - 1], cap[j], color)
            else:
                self.quad(bot[j - 1], cap[j - 1], cap[j], bot[j], color)

    def beam(self, a, b, r, color, n=8, top=None):
        y = norm(sub(b, a))
        x = norm(cross(y, (0, 0, 1) if abs(y[2]) < 0.99 else (1, 0, 0)))
        self._frustum(a, b, x, cross(x, y), r, color, n, top)

    def ball(self, pos, r, color, n=10, rings=6):
        u, v, w = r if isinstance(r, (tuple, list)) else (r, r, r)
        prev = []
        for j in range(rings + 1):
            f = pi * (j / rings - 0.5)
            row = [
                add(
                    pos,
                    (
                        u * cos(f) * cos(tau * i / n),
                        v * sin(f),
                        w * cos(f) * sin(tau * i / n),
                    ),
                )
                for i in range(n)
            ]
            if j:
                for i in range(n):
                    if j == 1:
                        self.tri(prev[i], row[i - 1], row[i], color)
                    elif j == rings:
                        self.tri(prev[i - 1], row[i], prev[i], color)
                    else:
                        self.quad(prev[i - 1], row[i - 1], row[i], prev[i], color)
            prev = row

    def dump(self, f, name):
        """Little-endian packed arrays, read once by bake.gd in a disposable project."""
        if self.v.itemsize != 4 or self.i.itemsize != 4:
            raise RuntimeError("32-bit array elements required")
        p = name.encode()
        f.write(struct.pack("<I", len(p)))
        f.write(p)
        f.write(struct.pack("<I", len(self.v) // 3))
        self.v.tofile(f)
        self.n.tofile(f)
        self.c.tofile(f)
        f.write(struct.pack("<I", len(self.i)))
        self.i.tofile(f)


SCENES = {
    "town": "scene_01_town_dawn",
    "wild": "scene_02_field_swamp_forest",
    "royal": "scene_03_royal_castle",
}
TITLE = {
    "town": "晨光村 · Dawn Village",
    "wild": "毒沼与盗贼林 · Poison Swamp & Bandit Forest",
    "royal": "王城与王座厅 · Royal Castle & Throne Room",
}
PORTALS = {
    "town": [
        ("Swamp", 0, -12, "wild", "south", "北门 → 毒沼与盗贼林"),
        ("Castle", 13.2, 0, "royal", "west", "东门 → 王城与王座厅"),
    ],
    "wild": [
        ("Town", 0, 11.6, "town", "north", "南门 → 返回晨光村"),
        ("Castle", 13.6, 0, "royal", "west", "东路 → 前往王城"),
    ],
    "royal": [
        ("Town", 0, 10.6, "town", "east", "南门 → 返回晨光村"),
        ("Swamp", -12.2, 0, "wild", "east", "西门 → 毒沼与盗贼林"),
    ],
}


def vec(p):
    return "Vector3(" + ", ".join(f"{v:g}" for v in p) + ")"


O = (0, 0, 0)


class Scene:
    """A .tscn hierarchy with optional terrain physics, bounds and DoorPortal metadata.

    Known keys refer to the original three regions. New keys default to their own name
    as the scene ID and have no portals until explicitly configured. Set region=False for a standalone prop.
    """

    def __init__(
        self,
        key,
        *,
        scene_id=None,
        title=None,
        bounds=None,
        portals=None,
        directory="scenes/regions",
        region=True,
        uid=None,
        light_energy=1.55,
        light_blur=1.6,
        light_rgb=(1, 0.932, 0.813),
    ):
        self.key = key
        self.sid = scene_id or SCENES.get(key, key)
        if not all(re.fullmatch(r"[a-z][a-z0-9_]*", v) for v in (self.key, self.sid)):
            raise ValueError(
                "Use a lowercase asset key and scene_id with digits and underscores"
            )
        if directory not in ("scenes/regions", "scenes/dungeons", "art/prefabs"):
            raise ValueError("Unsupported output directory")
        if scene_id is not None and key in SCENES and self.sid != SCENES[key]:
            raise ValueError("Use a fresh key for new models")
        self.directory = directory
        self.folder = f"res://{directory}/{key}/"
        self.uid = uid or ("uid://dqikrjyoexpt1" if key == "town" else None)
        if self.uid and not re.fullmatch(r"uid://[a-z0-9]+", self.uid):
            raise ValueError(f"Invalid Godot UID {self.uid}")
        root = self.sid.title().replace("_", "")

        self.ext = {}
        self._numbered_refs = 0
        self.shapes = {}
        self.nodes = []
        self.paths = set()
        self.models = {}
        self.seen = set()
        if not region:
            self.nodes.append(f'[node name="{root}" type="Node3D"]')
            return
        title = title or TITLE.get(key, root)
        if any(c in title for c in ('"', "\n", "\\")):
            raise ValueError("Invalid title")
        w, h = bounds or {"town": (30, 26), "wild": (32, 26), "royal": (28, 24)}.get(
            key, (30, 26)
        )
        if min(w, h) < 4:
            raise ValueError("Region bounds must allow room for the walls")
        margin = 1.05 if key == "royal" else 0.8
        W, H = w / 2 - margin, h / 2 - margin
        portals = PORTALS.get(key, []) if portals is None else portals
        script = self.ref("Script", "res://scripts/world/dq3_scene_chunk.gd")
        door = (
            self.ref("Script", "res://scripts/world/door_portal.gd")
            if portals
            else None
        )
        self.nodes.append(
            f'[node name="{root}" type="Node3D"]\nscript = {script}\nscene_id = "{self.sid}"\nscene_title = "{title}"\nbounds_size = Vector2({w}, {h})'
        )
        self.solid("Ground", (0, -0.5, 0), (w + 4, 1, h + 4))
        ib = self.group("InvisibleBounds")
        for k, x, z in [("N", 0, -1), ("S", 0, 1), ("E", 1, 0), ("W", -1, 0)]:
            self.solid(
                "Bound" + k,
                (x * (W + 0.3), 2, z * (H + 0.3)),
                (0.6 if x else w, 4, 0.6 if z else h),
                parent=ib,
            )
        trg = self.node(
            "RegionTrigger", "Area3D", extra="collision_layer = 32\ncollision_mask = 2"
        )
        self.shape(trg, (0, 4, 0), (w, 8, h))
        for name, x, z, dest, tag, label in portals:
            pa = self.node(
                "PortalTo" + name,
                "Area3D",
                (x, 0, z),
                -90 if x else 0,
                extra=f'collision_layer = 32\ncollision_mask = 2\nscript = {door}\ntarget_scene = "res://scenes/regions/{SCENES.get(dest, dest)}.tscn"\nspawn_tag = "{tag}"\nportal_label = "{label}"',
            )
            self.group("PortalVisual", parent=pa)
            self.shape(pa, (0, 1, 0), (2, 2, 1))
        self.node(
            "MorningLight",
            "DirectionalLight3D",
            yaw=-51,
            rx=-48,
            extra=f"light_color = Color({light_rgb[0]}, {light_rgb[1]}, {light_rgb[2]}, 1)\nlight_energy = {light_energy}\nshadow_enabled = true\nshadow_blur = {light_blur}\ndirectional_shadow_max_distance = 72.0\ndirectional_shadow_blend_splits = true",
        )

    def ref(self, typ, path, *, alias=None):
        """Keep named external resources stable without renumbering generated IDs."""
        if path not in self.ext:
            if alias is not None:
                if not re.fullmatch("[A-Za-z][A-Za-z_0-9]*", alias) or any(
                    alias == rid for _, rid in self.ext.values()
                ):
                    raise ValueError(f"Invalid or duplicate resource ID {alias}")
                self.ext = {path: (typ, alias), **self.ext}
            else:
                self._numbered_refs += 1
                self.ext[path] = (typ, f"{self._numbered_refs}_{typ}")
        return 'ExtResource("' + self.ext[path][1] + '")'

    def node(
        self,
        name,
        typ,
        pos=O,
        yaw=0,
        parent=".",
        scale=1,
        rx=0,
        rz=0,
        extra="",
        instance="",
    ):
        if parent != "." and parent not in self.paths:
            raise ValueError(f"Unknown parent: {parent}")
        if not name or any(c in name for c in '.:/@"%\n\\'):
            raise ValueError(f"Invalid node name: {name}")
        prefix = parent + "/" if parent != "." else ""
        if prefix + name in self.paths:
            i = 2
            while prefix + name + str(i) in self.paths:
                i += 1
            name += str(i)
        path = prefix + name
        self.paths.add(path)
        tp = ' type="' + typ + '"' if not instance else ""
        line = (
            f'[node name="{name}"{tp} parent="{parent}"'
            + (" instance=" + instance if instance else "")
            + "]"
        )
        if pos != O:
            line += "\nposition = " + vec(pos)
        if yaw or rx or rz:
            line += "\nrotation = " + vec(map(radians, (rx, yaw, rz)))
        if scale != 1:
            line += "\nscale = " + vec(
                scale if isinstance(scale, (tuple, list)) else (scale,) * 3
            )
        if extra:
            line += "\n" + extra
        self.nodes.append(line)
        return path

    def group(self, name, pos=O, yaw=0, parent=".", scale=1, rx=0, rz=0):
        return self.node(name, "Node3D", pos, yaw, parent, scale, rx, rz)

    def mesh(self, name, m, pos=O, yaw=0, parent=".", scale=1, rx=0, rz=0, extra=""):
        if m not in self.models:
            if not m.v:
                raise ValueError("Empty mesh: " + name)
            base = (
                re.sub(
                    "[^a-z0-9_]+", "_", re.sub("([a-z])([A-Z])", r"\1_\2", name).lower()
                ).strip("_")
                or "mesh"
            )
            slug = base
            i = 2
            while slug in self.seen:
                slug = base + "_" + str(i)
                i += 1
            self.seen.add(slug)
            self.models[m] = self.folder + slug + ".res"
        ref = self.ref("ArrayMesh", self.models[m])
        return self.node(
            name,
            "MeshInstance3D",
            pos,
            yaw,
            parent,
            scale,
            rx,
            rz,
            "mesh = " + ref + ("\n" + extra if extra else ""),
        )

    def asset(self, name, path, pos=O, yaw=0, parent=".", scale=1, rx=0, rz=0):
        return self.node(
            name,
            "",
            pos,
            yaw,
            parent,
            scale,
            rx,
            rz,
            instance=self.ref("PackedScene", path),
        )

    def shape(self, parent, pos, size):
        dim = vec(size)
        if dim not in self.shapes:
            self.shapes[dim] = "Box_" + str(len(self.shapes) + 1)
        self.node(
            "CollisionShape3D",
            "CollisionShape3D",
            pos,
            parent=parent,
            extra=f'shape = SubResource("{self.shapes[dim]}")',
        )

    def solid(self, name, pos, size, yaw=0, parent=".", rx=0, rz=0):
        p = self.node(
            name,
            "StaticBody3D",
            pos,
            yaw,
            parent,
            rx=rx,
            rz=rz,
            extra="collision_mask = 0",
        )
        self.shape(p, O, size)
        return p

    def scene_text(self):
        header = f' uid="{self.uid}"' if self.uid else ""
        out = ["[gd_scene format=3" + header + "]"]
        if self.ext:
            out.append(
                "\n".join(
                    f'[ext_resource type="{typ}" path="{p}" id="{rid}"]'
                    for p, (typ, rid) in self.ext.items()
                )
            )
        out.extend(
            f'[sub_resource type="BoxShape3D" id="{rid}"]\nsize = {dim}'
            for dim, rid in self.shapes.items()
        )
        return "\n\n".join(out + self.nodes) + "\n"
