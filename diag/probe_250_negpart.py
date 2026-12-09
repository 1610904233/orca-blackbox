#!/usr/bin/env python3
# probe_250_negpart.py — structure probe for Feishu #250 (Add Negative Part).
# A = 27mm cube. Slice+export gcode G0 (baseline). Object menu ->
# Add Negative Part -> Load... -> part.stl (10mm cube). Check model_settings
# subtype and re-slice: the negative region must reduce the extruded material.
import re
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250neg]"
PART = HERE / "fixtures" / "part.stl"


def config_parts(path):
    z = zipfile.ZipFile(path)
    if "Metadata/model_settings.config" not in z.namelist():
        return "", []
    cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    blocks = []
    for m in re.finditer(r'<part id="(\d+)"([^>]*)>(.*?)</part>', cfg, re.S):
        attrs = m.group(2)
        sub = re.search(r'subtype="([^"]+)"', attrs)
        name = re.search(r'key="name" value="([^"]+)"', m.group(3))
        blocks.append((m.group(1), sub.group(1) if sub else "",
                       name.group(1) if name else ""))
    return cfg, blocks


def gcode_stats(path):
    txt = Path(path).read_text(errors="replace")
    used = re.search(r"; filament used \[mm\]\s*=\s*([0-9.]+)", txt)
    max_e = 0.0
    for m in re.finditer(r"^G1[^\n]*\bE([0-9.]+)", txt, re.M):
        max_e = max(max_e, float(m.group(1)))
    return (float(used.group(1)) if used else None, round(max_e, 2),
            len(txt))


def main() -> int:
    import argparse
    import ctypes

    import m7_common as m7
    import m8x_152 as c152
    import m8x_158 as c158
    import m8x_238_export_gcode_gate as c238
    import m8x_241_auto_orient as c241
    from harness import export_util, import_util, winutil
    from m3_common import add_common_args, boot_session, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        m7.op_add_primitive(session, "cube")
        time.sleep(1.5)

        g0 = Path(args.datadir).parent / "probe_250_neg_g0.gcode"
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        exp0 = export_util.export_gcode(session, g0)
        print(f"{LOG} G0 sliced={sliced0} exported={exp0} "
              f"stats={gcode_stats(g0) if exp0 else None}")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)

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
            if any("negative" in (r or "").lower() for r in rows):
                print(f"{LOG} object menu @({cx},{cy}) rows={rows[:12]}")
                got = cand
                break
            m7.dismiss_menus(session)
        if not got:
            print(f"{LOG} no object menu")
            return 1

        sub = m7.click_menu_row(session, got[0], got[1], "Add Negative Part",
                                nested=True)
        if not sub:
            print(f"{LOG} negative-part submenu did not open")
            m7.dismiss_menus(session)
            return 1
        _idx, (shwnd, shmenu) = sub
        rows = [l for _i, l in m7.list_menu(shmenu)]
        print(f"{LOG} Add Negative Part submenu rows={rows}")
        load_row = next((r for r in rows if "load" in (r or "").lower()),
                        None)
        idx = m7.click_menu_row(session, shwnd, shmenu, load_row) \
            if load_row else None
        print(f"{LOG} load row={load_row!r} idx={idx}")
        if idx is None:
            m7.dismiss_menus(session)
            return 1
        dlg = m7.wait_dialog(session.pid, timeout_s=8.0)
        print(f"{LOG} file dialog={dlg and dlg[1]!r}")
        if not dlg:
            return 1
        edit = export_util.find_edit(dlg[3])
        winutil.select_all(edit)
        winutil.msg_text(edit, str(PART))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)
        import_util.accept_import_dialog(session, timeout_s=6.0)
        time.sleep(3.0)

        p1 = Path(args.datadir).parent / "probe_250_neg.3mf"
        if p1.exists():
            p1.unlink()
        print(f"{LOG} save={m7.save_project_as(session, p1)}")
        cfg, parts = config_parts(p1)
        print(f"{LOG} parts={parts}")
        print(f"{LOG} info={m7.object_info_text(session)[:110]!r}")

        g1 = Path(args.datadir).parent / "probe_250_neg_g1.gcode"
        sliced1 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        exp1 = export_util.export_gcode(session, g1)
        print(f"{LOG} G1 sliced={sliced1} exported={exp1} "
              f"stats={gcode_stats(g1) if exp1 else None}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
