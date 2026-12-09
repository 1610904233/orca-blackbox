#!/usr/bin/env python3
# probe_250_addpart.py — structure probe for Feishu #249 (模型右键「Add Part」).
# Add a 27mm cube A, open the object menu -> Add Part submenu, dump rows, pick
# the file-load row, choose fixtures/part.stl (10mm cube), then report the
# saved project's part structure (meshes per build item) and the tree rows.
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250part]"
PART = HERE / "fixtures" / "part.stl"


def part_structure(path):
    """[meshes_per_build_item] (components resolved recursively)."""
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(path)
    root_name = "3D/3dmodel.model"
    roots = {root_name: ET.fromstring(z.read(root_name))}
    for name in z.namelist():
        if name.endswith(".model") and name != root_name:
            try:
                roots[name] = ET.fromstring(z.read(name))
            except ET.ParseError:
                pass

    def ln(t):
        return t.rsplit("}", 1)[-1]

    def attr(el, local):
        for k, v in el.attrib.items():
            if k.rsplit("}", 1)[-1] == local:
                return v
        return None

    objs = {}
    for fname, rt in roots.items():
        for el in rt.iter():
            if ln(el.tag) == "object":
                objs[(fname, el.get("id"))] = el
    items = [it for it in roots[root_name].iter() if ln(it.tag) == "item"]

    def count(fname, oid, depth=0):
        el = objs.get((fname, oid))
        if el is None or depth > 8:
            return 0
        n = 0
        for ch in el:
            if ln(ch.tag) == "mesh":
                n += 1
            elif ln(ch.tag) == "components":
                for c in ch:
                    if ln(c.tag) != "component":
                        continue
                    p = attr(c, "path")
                    n += count(p.lstrip("/") if p else fname,
                               c.get("objectid"), depth + 1)
        return n

    return [count(root_name, it.get("objectid")) for it in items]


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_152 as c152
    import m8x_241_auto_orient as c241
    from harness import export_util, import_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        m7.op_add_primitive(session, "cube")
        time.sleep(1.5)
        p0 = Path(args.datadir).parent / "probe_249_p0.3mf"
        if p0.exists():
            p0.unlink()
        print(f"{LOG} P0 save={m7.save_project_as(session, p0)} "
              f"parts={part_structure(p0)}")

        got = None
        for cx, cy in ((1173, 536), (1172, 521), (1173, 550), (1160, 530),
                       (1185, 530)):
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
            if any("add part" in (r or "").lower() for r in rows):
                print(f"{LOG} object menu @({cx},{cy}) rows={rows[:10]} ...")
                got = cand
                break
            m7.dismiss_menus(session)
        if not got:
            print(f"{LOG} no object menu")
            return 1

        sub = m7.click_menu_row(session, got[0], got[1], "Add Part",
                                nested=True)
        if not sub:
            print(f"{LOG} Add Part submenu did not open")
            m7.dismiss_menus(session)
            return 1
        _idx, (shwnd, shmenu) = sub
        rows = [l for _i, l in m7.list_menu(shmenu)]
        print(f"{LOG} Add Part submenu rows={rows}")

        row = next((r for r in rows if "load" in (r or "").lower()),
                   rows[0] if rows else None)
        print(f"{LOG} choosing {row!r}")
        idx = m7.click_menu_row(session, shwnd, shmenu, row) \
            if row else None
        print(f"{LOG} submenu idx={idx}")
        if idx is None:
            m7.dismiss_menus(session)
            return 1

        dlg = m7.wait_dialog(session.pid, timeout_s=8.0)
        print(f"{LOG} file dialog={dlg and dlg[1]!r}")
        if not dlg:
            return 1
        edit = export_util.find_edit(dlg[3])
        if edit is None:
            print(f"{LOG} no edit")
            return 1
        winutil.select_all(edit)
        winutil.msg_text(edit, str(PART))
        import ctypes
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)
        import_util.accept_import_dialog(session, timeout_s=6.0)
        time.sleep(3.0)

        print(f"{LOG} tree rows={c241.object_rows(session)}")
        p1 = Path(args.datadir).parent / "probe_249_p1.3mf"
        if p1.exists():
            p1.unlink()
        print(f"{LOG} P1 save={m7.save_project_as(session, p1)} "
              f"parts={part_structure(p1)}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
