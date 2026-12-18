#!/usr/bin/env python3
# probe_286_calib7.py — full #286 two-object workflow calibration:
# painted Benchy + Cube; baseline vs enable_support=1 + flush_infill=1 +
# flush_support=1 + prime_volume=40 + flush_into_objects=1 on Cube only.
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p286g]"


def parse_obj(fn):
    txt = open(fn, encoding="utf-8", errors="replace").read()
    keys = ("flush_into_infill", "flush_into_objects", "flush_into_support",
            "prime_volume", "enable_support", "enable_prime_tower",
            "support_filament", "support_interface_filament",
            "different_settings_to_system")
    echo = {}
    for s0 in txt.splitlines():
        s = s0.strip()
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", s)
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    used = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    cur_obj = "?"
    cur_type = "Unknown"
    tool = None
    x = y = None
    obj_type_tool = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    obj_tool = defaultdict(lambda: defaultdict(float))
    support = defaultdict(lambda: defaultdict(float))
    tower_vol = defaultdict(float)
    tower_len = defaultdict(float)
    support_types = set()
    first_lc = None
    seq = []
    for i, raw in enumerate(txt.splitlines()):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s]+)", s)
        if m:
            cur_obj = m.group(1)
            continue
        if s.startswith("EXCLUDE_OBJECT_END"):
            cur_obj = "?"
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            if "support" in cur_type.lower():
                support_types.add(cur_type)
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            tool = int(mt.group(1))
            seq.append((i, tool))
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None and y is not None else 0
        e = float(me.group(1)) if me else 0
        if e > 0 and l > 1e-6:
            obj_type_tool[cur_obj][cur_type][tool] += l
            obj_tool[cur_obj][tool] += l
            if cur_type == "Prime tower":
                tower_len[cur_type] += l
                tower_vol[tool] += e * 2.40528
            if "support" in cur_type.lower():
                support[cur_type][tool] += l
        x, y = nx, ny
    post = [t for i, t in seq
            if first_lc is not None and i > first_lc]
    return dict(echo={k: echo.get(k) for k in keys},
                used=used.group(1) if used else None,
                obj_tool={k: dict(v) for k, v in obj_tool.items()},
                obj_type_tool={o: {t: dict(d) for t, d in v.items()}
                               for o, v in obj_type_tool.items()},
                support={k: dict(v) for k, v in support.items()},
                support_types=sorted(support_types),
                tower_vol={str(k): round(v, 2) for k, v in tower_vol.items()},
                tower_len=round(tower_len.get("Prime tower", 0), 1),
                post_n=len(post), post_tools=dict(Counter(post)))


def report(tag, fn):
    a = parse_obj(fn)
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} used={a['used']!r} post={a['post_n']} "
          f"tools={a['post_tools']} support_types={a['support_types']}")
    print(f"{LOG} {tag} obj_tools="
          f"{ {k: {str(t): round(v,1) for t,v in sorted(d.items())} for k,d in a['obj_tool'].items()} }")
    print(f"{LOG} {tag} support="
          f"{ {k: {str(t): round(v,1) for t,v in sorted(d.items())} for k,d in a['support'].items()} }")
    print(f"{LOG} {tag} tower_len={a['tower_len']} tower_vol={a['tower_vol']}")
    for obj, types in sorted(a["obj_type_tool"].items()):
        print(f"{LOG} {tag} [{obj}]="
              f"{ {t: {str(k): round(v,1) for k,v in sorted(d.items())} for t,d in sorted(types.items())} }")
    return a


def add_cube(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Primitive",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _i, (sh, shm) = sub
    rows = [l for _j, l in m7.list_menu(shm)]
    print(f"{LOG} primitive rows={rows}")
    ok = m7.click_menu_row(session, sh, shm, "Cube") is not None
    m7.dismiss_menus(session)
    time.sleep(1.5)
    return ok


def ocr_rows(session, y0, y1, x0=0, x1=430, scale=4):
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return []
    words = mdu.ocr_words_img(crop, scale=scale)
    items = sorted([(w, x + x0, y + y0, ww, hh)
                    for w, x, y, ww, hh in words],
                   key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            groups[-1][0] = sum(t[2] + t[4] / 2
                                for t in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    return [(int(cy), " ".join(t[0] for t in sorted(v, key=lambda q: q[1])), v)
            for cy, v in groups]


def click_tree_cube(session):
    from harness import winutil
    import m7_common as m7
    rows = ocr_rows(session, 520, 680)
    print(f"{LOG} tree rows={[(y, t) for y, t, v in rows]}")
    hit = next(((y, t, v) for y, t, v in rows
                if "cube" in t.lower() or "立方" in t), None)
    if hit:
        y, t, v = hit
        # click near left side of row
        cx = 60
        cy = y
    else:
        # Between Plate row and Outside row: second object row
        print(f"{LOG} cube row OCR missed; click fixed second row y~588")
        cx, cy = 60, 588
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.0)
    info = m7.object_info_text(session)
    print(f"{LOG} after tree click @({cx},{cy}) info={info[:80]!r}")
    return "cube" in info.lower() or "立方" in info or "cube" in str(info).lower()


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import m8x_279_support_filament_combo as c279
    import m8x_283_wipe_tower_combo as t283
    import m8x_285_ooze_prevention_combo as t285
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    import probe_286_calib2 as p286b
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    g0 = w / "probe286g_0.gcode"
    g1 = w / "probe286g_1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={t283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={t285.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        print(f"{LOG} pt={pt}")
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} pal={pal_ok}")
        if pal_ok:
            tiles = m8x_193.palette_tile_points(session)
            target = (174, 193, 0)
            best = None
            for tpt in tiles:
                col = m8x_193.region_rgb(session, tpt, r=3)
                d = m8x_193.rgb_dist(col, target) if col else 1e9
                if best is None or d < best[1]:
                    best = (tpt, d)
            blob = m8x_193.blob_at(session, pt)
            print(f"{LOG} blob={blob} best={best}")
            if best:
                t283.paint_serpentine(session, blob, best[0])
            m8x_193.close_paint_gizmo(session, px)
            time.sleep(1.0)
        print(f"{LOG} add_cube={add_cube(session)}")
        print(f"{LOG} info after cube={m7.object_info_text(session)[:80]!r}")
        if c283.slice_export(session, g0, "baseline"):
            report("baseline", g0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab="
              f"{pp.click_tab(session, 'Support', 'support')}")
        time.sleep(0.8)
        ok_en, b_en, a_en, etxt = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(1.2)
        print(f"{LOG} mm_tab="
              f"{pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(0.8)
        ok_if, _, _, ifrow = c283.set_checkbox(
            session, lambda t: "flush" in t and "infill" in t, True,
            "flush_infill")
        ok_pv, opv, npv, _ = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} infill={ok_if} pv={opv!r}->{npv!r}")
        time.sleep(0.8)
        import probe_286_calib as p286
        print(f"{LOG} scope Objects={p286.click_scope(session, 'Objects')}")
        print(f"{LOG} cube_select={click_tree_cube(session)}")
        print(f"{LOG} obj tab={p286b.click_obj_mm_tab(session)}")
        time.sleep(0.8)
        print(f"{LOG} obj rows={[(y,t) for y,t,v in ocr_rows(session, 735, 1040, scale=3)][:20]}")
        ok_ob, b_ob, a_ob, t_ob = p286b.set_obj_checkbox(
            session, lambda t: "flush" in t and "this object" in t, True,
            "flush_into_objects")
        print(f"{LOG} flush_objects={ok_ob} {b_ob}->{a_ob} {t_ob!r}")
        time.sleep(0.8)
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(HERE / "artifacts" / "p286g_obj.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        if c283.slice_export(session, g1, "combo"):
            b = report("baseline", g0) if g0.exists() else None
            a = report("combo", g1)
            if b:
                print(f"{LOG} diff tower_vol base={b['tower_vol']} "
                      f"combo={a['tower_vol']}")
                print(f"{LOG} diff post base={b['post_n']} combo={a['post_n']}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
