#!/usr/bin/env python3
# make_two_shells_fixture.py — generate fixtures/two_shells.stl
#
# #247 前置「1 个含多个不相连壳体的模型」：两个 16mm 立方体，沿 X 相距
# 50mm（互不相连），写进同一个 STL → 导入后是 1 个对象、2 个壳体。
# Split to objects 应把它拆成 2 个独立对象。
#
#   python diag/make_two_shells_fixture.py
import math
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "fixtures" / "two_shells.stl"

CUBE = 16.0
CENTERS = (-25.0, 25.0)
faces = [
    (0, 1, 3), (0, 3, 2),   # -X
    (4, 6, 7), (4, 7, 5),   # +X
    (0, 4, 5), (0, 5, 1),   # -Y
    (2, 3, 7), (2, 7, 6),   # +Y
    (0, 2, 6), (0, 6, 4),   # -Z
    (1, 5, 7), (1, 7, 3),   # +Z
]


def tri_normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return nx / ln, ny / ln, nz / ln


with open(OUT, "wb") as f:
    f.write(b"orca-blackbox two_shells fixture".ljust(80, b" "))
    f.write(struct.pack("<I", len(faces) * len(CENTERS)))
    for cx in CENTERS:
        verts = []
        for x in (-CUBE / 2, CUBE / 2):
            for y in (-CUBE / 2, CUBE / 2):
                for z in (0.0, CUBE):     # bottom on the bed
                    verts.append((x + cx, y, z))
        for idx in faces:
            a, b, c = (verts[i] for i in idx)
            n = tri_normal(a, b, c)
            f.write(struct.pack("<3f", *n))
            for v in (a, b, c):
                f.write(struct.pack("<3f", *v))
            f.write(struct.pack("<H", 0))

print(f"wrote {OUT} ({OUT.stat().st_size} bytes), "
      f"{len(faces) * len(CENTERS)} triangles, 2 shells")
