#!/usr/bin/env python3
# make_broken_cube_fixture.py — generate fixtures/broken_cube_hole.stl
#
# #246 前置「含孔洞/非流形边的模型」：20 mm 立方体删掉 +Z 面的 2 个三角形，
# 留下一个 20×20 的方形孔（4 条边界边）。Fix Model 应把孔补上（回到 12 个
# 三角形 / 0 条边界边）。
#
#   python diag/make_broken_cube_fixture.py
import math
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "fixtures" / "broken_cube_hole.stl"

CUBE = 20.0
verts = []
for x in (-CUBE / 2, CUBE / 2):
    for y in (-CUBE / 2, CUBE / 2):
        for z in (-CUBE / 2, CUBE / 2):
            verts.append((x, y, z))
faces = [
    (0, 1, 3), (0, 3, 2),   # -X
    (4, 6, 7), (4, 7, 5),   # +X
    (0, 4, 5), (0, 5, 1),   # -Y
    (2, 3, 7), (2, 7, 6),   # +Y
    (0, 2, 6), (0, 6, 4),   # -Z
    # +Z face deliberately missing: (1,5,7),(1,7,3)
]
# lift so the bottom sits on z=0 (same convention as the other fixtures)
verts = [(x, y, z + CUBE / 2) for x, y, z in verts]


def tri_normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return nx / ln, ny / ln, nz / ln


with open(OUT, "wb") as f:
    f.write(b"orca-blackbox broken_cube_hole fixture".ljust(80, b" "))
    f.write(struct.pack("<I", len(faces)))
    for idx in faces:
        a, b, c = (verts[i] for i in idx)
        n = tri_normal(a, b, c)
        f.write(struct.pack("<3f", *n))
        for v in (a, b, c):
            f.write(struct.pack("<3f", *v))
        f.write(struct.pack("<H", 0))

print(f"wrote {OUT} ({OUT.stat().st_size} bytes), "
      f"{len(faces)} triangles, open +Z face")
