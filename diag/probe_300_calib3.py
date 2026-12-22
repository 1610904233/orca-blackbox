#!/usr/bin/env python3
# probe_300_calib3.py — actually click Subdivision mesh on 3DBenchy, measure
# triangle count change and support regeneration.
import re
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p300c]"


def tri_count_3mf(path):
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if n.endswith(".model"):
                    txt = z.read(n).decode("utf-8", "replace")
                    c = txt.count("<triangle ")
                    if c:
                        print(f"{LOG} 3mf {n} triangles={c}")
                        return c
    except Exception as e:
        print(f"{LOG} 3mf error {e!r}")
    return -1


def analyze(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    tm = Counter()
    cur = "?"
    lens = Counter()
    import math
    x = y = None
    for raw in lines:
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur = s[6:].strip()
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if e > 0 and nx is not None and ny is not None:
            tm[cur] += 1
            lens[cur] += math.hypot(nx - x, ny - y) if x is not None else 0
        x, y = nx, ny
    sl = sum(v for k, v in tm.items() if "support" in k.lower())
    sllen = sum(v for k, v in lens.items() if "support" in k.lower())
    print(f"{LOG} {path.name} size={path.stat().st_size} support_moves={sl} "
          f"support_len={sllen:.1f} types={dict(tm)}")
    print(f"{LOG} type_len={ {k: round(v,1) for k,v in lens.items()} }")
    return tm, lens


def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_238_export_gcode_gate as c238
    import m8x_241_auto_orient as c241
    import m8x_279_support_filament_combo as c279
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, mixing_util, winutil
    from harness import export_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    p1 = out_dir / "probe300c_p1.3mf"
    g1 = out_dir / "probe300c_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c290.add_benchy(session)}")
        time.sleep(2.0)
        info0 = m7.object_info_text(session)
        print(f"{LOG} info0={info0[:200]!r}")
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.4)
        sx, sy = m7.client(session, 1170, 527)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.6)
        winutil.real_right_click_screen(sx, sy)
        got = c152._poll_menu_at(session, sx, sy, timeout_s=4.0)
        print(f"{LOG} menu got={bool(got)}")
        if not got:
            return 0
        labels = [(i, l) for i, l in m7.list_menu(got[1])]
        print(f"{LOG} labels={labels[:8]}")
        idx = m7.click_menu_row(session, got[0], got[1], "Subdivision")
        print(f"{LOG} clicked subdiv idx={idx}")
        time.sleep(4.0)
        tops = [(c, t, r) for c, t, r, h in mixing_util.toplevel(session.pid)
                if h != session.hwnd]
        print(f"{LOG} after click toplevels={tops}")
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if h != session.hwnd and c == "#32770":
                kids = [(k.strip(), rr, ch) for k, rr, ch in
                        export_util._children_texts(h) if k.strip()]
                print(f"{LOG} dialog {t!r} kids={kids}")
                for k, rr, ch in kids:
                    if k.strip().lower() in ("ok", "yes", "apply",
                                             "confirm", "subdivide"):
                        cx, cy = (rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2
                        winutil.user32.SetCursorPos(cx, cy)
                        time.sleep(0.2)
                        winutil.real_click_screen(cx, cy)
                        time.sleep(1.0)
                        print(f"{LOG} clicked dialog {k!r}")
                        break
        time.sleep(3.0)
        info1 = m7.object_info_text(session)
        print(f"{LOG} info1={info1[:240]!r}")
        if c241.save_project(session, p1):
            tri_count_3mf(p1)
        # enable support and slice after subdivision
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} tab={pp.click_tab(session, 'Support', 'support')}")
        ok_en, b_en, a_en, etxt = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support={ok_en} {b_en}->{a_en} row={etxt!r}")
        sliced = c290.slice_export(session, g1, "after")
        print(f"{LOG} after slice={sliced}")
        if g1.exists():
            analyze(g1)
        # check context menu row again? select via right click at same point
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        winutil.real_right_click_screen(sx, sy)
        got2 = c152._poll_menu_at(session, sx, sy, timeout_s=3.0)
        if got2:
            labels2 = [(i, l) for i, l in m7.list_menu(got2[1])]
            print(f"{LOG} menu after subdiv={labels2[:8]}")
            m7.dismiss_menus(session)
        info2 = m7.object_info_text(session)
        print(f"{LOG} info2={info2[:240]!r}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
