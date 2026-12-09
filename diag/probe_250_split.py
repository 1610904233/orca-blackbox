#!/usr/bin/env python3
# probe_250_split.py — structure probe for Feishu #247 (模型右键「拆分」).
# Import fixtures/two_shells.stl (1 object, 2 disconnected 16mm cubes), open
# the object menu -> Split submenu, dump rows, click Split to objects, then
# report tree rows + per-mesh shells.
import ctypes
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250split]"
FIX = HERE / "fixtures" / "two_shells.stl"


def mesh_stats(path):
    """[(tris, boundary_edges, shells)] per <mesh>."""
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(path)
    out = []
    for name in z.namelist():
        if not name.endswith(".model"):
            continue
        try:
            root = ET.fromstring(z.read(name))
        except ET.ParseError:
            continue

        def ln(t):
            return t.rsplit("}", 1)[-1]

        for el in root.iter():
            if ln(el.tag) != "mesh":
                continue
            coords, tris = [], []
            for sub in el:
                if ln(sub.tag) == "vertices":
                    for v in sub:
                        coords.append((round(float(v.get("x")), 3),
                                       round(float(v.get("y")), 3),
                                       round(float(v.get("z")), 3)))
                elif ln(sub.tag) == "triangles":
                    for t in sub:
                        tris.append((int(t.get("v1")), int(t.get("v2")),
                                     int(t.get("v3"))))
            # weld by rounded coordinates (exporters may not share indices)
            uniq = {}
            ids = [uniq.setdefault(c, len(uniq)) for c in coords]
            par = list(range(len(uniq)))

            def f(x):
                while par[x] != x:
                    par[x] = par[par[x]]
                    x = par[x]
                return x

            for a, b, c in tris:
                a, b, c = ids[a], ids[b], ids[c]
                par[f(a)] = f(b)
                par[f(b)] = f(c)
            shells = len({f(i) for i in range(len(uniq))})
            out.append((name, len(tris), shells))
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_152 as c152
    import m8x_158 as c158
    import m8x_241_auto_orient as c241
    from harness import winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c158.import_model(session, FIX)
        time.sleep(3.0)
        print(f"{LOG} info: {m7.object_info_text(session)[:100]!r}")
        p0 = Path(args.datadir).parent / "probe_247_p0.3mf"
        if p0.exists():
            p0.unlink()
        print(f"{LOG} save P0={m7.save_project_as(session, p0)}")
        print(f"{LOG} P0 mesh={mesh_stats(p0)}")

        got = None
        for cx, cy in ((1130, 536), (1215, 536), (1173, 536), (1130, 520),
                       (1215, 520), (1140, 550), (1205, 550)):
            sx, sy = m7.client(session, cx, cy)
            winutil.force_set_foreground(session.hwnd)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.5)
            winutil.real_right_click_screen(sx, sy)
            cand = c152._poll_menu_at(session, sx, sy, timeout_s=2.5)
            if not cand:
                continue
            rows = [l for _i, l in m7.list_menu(cand[1])]
            if any("split" in (r or "").lower() for r in rows):
                print(f"{LOG} object menu @({cx},{cy}) rows={rows[:8]} ...")
                got = cand
                break
            print(f"{LOG} @({cx},{cy}) non-object menu {rows[:4]}")
            m7.dismiss_menus(session)
        if not got:
            print(f"{LOG} no object menu")
            return 1

        sub = m7.click_menu_row(session, got[0], got[1], "Split", nested=True)
        print(f"{LOG} split nested={sub}")
        if not sub:
            m7.dismiss_menus(session)
            return 1
        _idx, (shwnd, shmenu) = sub
        sub_rows = [l for _i, l in m7.list_menu(shmenu)]
        print(f"{LOG} split submenu rows={sub_rows}")
        choice = next((r for r in sub_rows
                       if "object" in (r or "").lower()), None)
        print(f"{LOG} choosing {choice!r}")
        if choice is None:
            m7.dismiss_menus(session)
            return 1
        idx = m7.click_menu_row(session, shwnd, shmenu, choice)
        m7.dismiss_menus(session)
        print(f"{LOG} split row idx={idx}")
        time.sleep(2.5)

        n = c241.object_rows(session)
        print(f"{LOG} tree rows after split={n}")
        p1 = Path(args.datadir).parent / "probe_247_p1.3mf"
        if p1.exists():
            p1.unlink()
        print(f"{LOG} save P1={m7.save_project_as(session, p1)}")
        print(f"{LOG} P1 mesh={mesh_stats(p1)}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
