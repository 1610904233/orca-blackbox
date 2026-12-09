#!/usr/bin/env python3
# make_part_fixture.py — generate fixtures/part.stl
#
# #249 前置「准备 part.stl」：一个 10mm 立方体（与主体 27mm Cube 尺寸不同，
# 便于在结构/包围盒上区分）。加入为 A 的部件后，A 的 build item 下应有
# 2 个 component 网格。
import math
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "fixtures" / "part.stl"
CUBE = 10.0

verts = []
for x in (-CUBE / 2, CUBE / 2):
    for y in (-CUBE / 2, CUBE / 2):
        for z in (0.0, CUBE):
            verts.append((x, y, z))
faces = [
    (0, 1, 3), (0, 3, 2),
    (4, 6, 7), (4, 7, 5),
    (0, 4, 5), (0, 5, 1),
    (2, 3, 7), (2, 7, 6),
    (0, 2, 6), (0, 6, 4),
    (1, 5, 7), (1, 7, 3),
]


def tri_normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return nx / ln, ny / ln, nz / ln


with open(OUT, "wb") as f:
    f.write(b"orca-blackbox part fixture".ljust(80, b" "))
    f.write(struct.pack("<I", len(faces)))
    for idx in faces:
        a, b, c = (verts[i] for i in idx)
        n = tri_normal(a, b, c)
        f.write(struct.pack("<3f", *n))
        for v in (a, b, c):
            f.write(struct.pack("<3f", *v))
        f.write(struct.pack("<H", 0))

print(f"wrote {OUT} ({OUT.stat().st_size} bytes), 10mm cube, 12 triangles")
