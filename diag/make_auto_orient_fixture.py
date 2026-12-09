#!/usr/bin/env python3
# make_auto_orient_fixture.py — generate fixtures/auto_orient_tilt.stl
#
# #241 前置「朝向不佳的对象」：一个 20 mm 立方体绕 X 轴倾斜 30°，最低处是一条
# 棱（贴盘面积 0），平放在盘上时没有任何面朝下。自动朝向（Auto Rotate）应把
# 它摆回面朝下（贴盘面积 400 mm²）。
#
# 生成方式：标准二进 ASCII STL 太啰嗦，这里写 binary STL（12 三角形）。
#   python diag/make_auto_orient_fixture.py
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "fixtures" / "auto_orient_tilt.stl"

CUBE = 20.0
TILT_DEG = 30.0

# 立方体 8 顶点（中心在原点）
verts = []
for x in (-CUBE / 2, CUBE / 2):
    for y in (-CUBE / 2, CUBE / 2):
        for z in (-CUBE / 2, CUBE / 2):
            verts.append((x, y, z))
# 6 个面，每个面 2 个三角形（外法线朝外）
faces = [
    (0, 1, 3), (0, 3, 2),   # -X
    (4, 6, 7), (4, 7, 5),   # +X
    (0, 4, 5), (0, 5, 1),   # -Y
    (2, 3, 7), (2, 7, 6),   # +Y
    (0, 2, 6), (0, 6, 4),   # -Z
    (1, 5, 7), (1, 7, 3),   # +Z
]
# 绕 X 轴旋转（行向量约定：y' = y cos - z sin, z' = y sin + z cos）
th = math.radians(TILT_DEG)
c, s = math.cos(th), math.sin(th)
rot = [(x, y * c - z * s, y * s + z * c) for x, y, z in verts]
zmin = min(v[2] for v in rot)
rot = [(x, y, z - zmin) for x, y, z in rot]   # 最低棱落在 z=0


def tri_normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return nx / ln, ny / ln, nz / ln


with open(OUT, "wb") as f:
    f.write(b"orca-blackbox auto_orient_tilt fixture".ljust(80, b" "))
    f.write(struct.pack("<I", len(faces)))
    for idx in faces:
        a, b, c3 = (rot[i] for i in idx)
        n = tri_normal(a, b, c3)
        f.write(struct.pack("<3f", *n))
        for v in (a, b, c3):
            f.write(struct.pack("<3f", *v))
        f.write(struct.pack("<H", 0))

print(f"wrote {OUT} ({OUT.stat().st_size} bytes), "
      f"tilt={TILT_DEG} deg, zmin=0")
