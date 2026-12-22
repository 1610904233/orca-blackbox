#!/usr/bin/env python3
# probe_300_calib2.py — locate object menu for 3DBenchy, click Subdivision
# mesh, measure triangle count / support regeneration.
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

LOG = "[p300b]"


def tri_count_3mf(path):
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if n.endswith(".model") and "Objects" in n:
                    txt = z.read(n).decode("utf-8", "replace")
                    return txt.count("<triangle ")
            for n in z.namelist():
                if n.endswith(".model"):
                    txt = z.read(n).decode("utf-8", "replace")
                    return txt.count("<triangle ")
    except Exception as e:
        print(f"{LOG} 3mf parse error {e!r}")
    return -1


def analyze(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    tm = Counter()
    cur = "?"
    for raw in lines:
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur = s[6:].strip()
            continue
        if s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")) and " E" in s:
            try:
                me = re.search(r"\bE(-?[0-9.]+)", s)
                if me and float(me.group(1)) > 0:
                    tm[cur] += 1
            except Exception:
                pass
    sl = sum(v for k, v in tm.items() if "support" in k.lower())
    print(f"{LOG} {path.name} size={path.stat().st_size} "
          f"support_moves={sl} types={dict(tm)}")
    return dict(tm), sl


def right_click_menu(session, x, y):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.3)
    sx, sy = m7.client(session, x, y)
    winutil.user32.SetCursorPos(sx, sy)
    time.sleep(0.25)
    winutil.real_click_screen(sx, sy)
    time.sleep(0.5)
    winutil.real_right_click_screen(sx, sy)
    got = c152._poll_menu_at(session, sx, sy, timeout_s=3.0)
    if not got:
        return None, []
    labels = [(i, l) for i, l in m7.list_menu(got[1])]
    return got, labels


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_241_auto_orient as c241
    import m8x_279_support_filament_combo as c279
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, mixing_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    p0 = out_dir / "probe300b_p0.3mf"
    p1 = out_dir / "probe300b_p1.3mf"
    g1 = out_dir / "probe300b_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c290.add_benchy(session)}")
        time.sleep(2.0)
        info0 = m7.object_info_text(session)
        print(f"{LOG} info0={info0[:200]!r}")
        cents = m7.find_centroids(session, limit=8)
        print(f"{LOG} centroids={cents}")
        # try centroids excluding bottom-right info panel-ish region
        cands = [(x, y) for (x, y) in cents if y < 850] or [(1172, 500)]
        cands += [(1172, 500), (1172, 450), (1100, 500)]
        got = None
        labels = []
        for cx, cy in cands:
            got, labels = right_click_menu(session, cx, cy)
            print(f"{LOG} right-click ({cx},{cy}) labels={labels}")
            if got and any("subdiv" in l.lower() for _i, l in labels):
                break
            m7.dismiss_menus(session)
            time.sleep(0.5)
            got = None
        if not got:
            print(f"{LOG} no object menu with subdiv")
            return 0
        hit = next(((i, l) for i, l in labels if "subdiv" in l.lower()), None)
        print(f"{LOG} subdiv hit={hit}")
        # save project before
        if c241.save_project(session, p0):
            print(f"{LOG} p0 triangles={tri_count_3mf(p0)}")
        idx = m7.click_menu_row(session, got[0], got[1], "Subdivision")
        print(f"{LOG} clicked subdiv idx={idx}")
        time.sleep(2.0)
        tops = [(c, t, r) for c, t, r, h in mixing_util.toplevel(session.pid)
                if h != session.hwnd]
        print(f"{LOG} after click toplevels={tops}")
        # answer any dialog default OK/Yes
        from harness import export_util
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
        time.sleep(4.0)
        info1 = m7.object_info_text(session)
        print(f"{LOG} info1={info1[:200]!r}")
        if c241.save_project(session, p1):
            print(f"{LOG} p1 triangles={tri_count_3mf(p1)}")
        # enable support and slice after subdiv
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} adv={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} tab={pp.click_tab(session, 'Support', 'support')}")
        ok_en, b_en, a_en, etxt = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support={ok_en} {b_en}->{a_en} row={etxt!r}")
        sliced = c290.slice_export(session, g1, "after")
        print(f"{LOG} after slice={sliced}")
        if g1.exists():
            analyze(g1)
        # reopen menu and see whether Subdivision still present
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        info2 = m7.object_info_text(session)
        print(f"{LOG} info2={info2[:200]!r}")
        cents2 = m7.find_centroids(session, limit=8)
        print(f"{LOG} centroids2={cents2}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
