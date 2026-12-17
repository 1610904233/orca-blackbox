#!/usr/bin/env python3
# probe_283_combo.py — #283 full combo calibration:
# 2 filaments + broad color-paint strokes + Developer mode + No sparse layers
# + prime tower settings + slice/export + detailed tower geometry report.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283combo]"
ART = HERE / "artifacts"


def screen_box_mean(x0, y0, x1, y1):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    patch = img[max(0, y0):y1, max(0, x0):x1]
    if not patch.size:
        return None
    return tuple(int(v) for v in patch.reshape(-1, 3).mean(axis=0))


def enable_developer_mode(session):
    import m8x_238_export_gcode_gate as c238
    from harness import winutil, export_util, topbar_util, process_panel as pp
    from m7_common import _menu_item_rect
    menu = topbar_util.open_dropdown_menu(session)
    if not menu:
        print(f"{LOG} devmode: no dropdown")
        return False
    _rect, mhwnd, hmenu = menu
    rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
    print(f"{LOG} devmode dropdown={rows}")
    idx = next((i for i, l in rows if "preference" in l.lower()), None)
    if idx is None:
        return False
    mr = _menu_item_rect(mhwnd, hmenu, idx)
    x, y = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(1.5)
    dlg = export_util.wait_toplevel(
        session.pid, lambda c, t, r: c == "#32770", timeout_s=8.0)
    print(f"{LOG} devmode prefs={dlg[:3] if dlg else None}")
    if not dlg:
        return False
    dhwnd, drect = dlg[3], dlg[2]

    def dev_labels():
        return [r for t, r, ch in export_util._children_texts(dhwnd)
                if t.strip().lower() == "developer mode"]

    cx = (drect[0] + drect[2]) // 2
    cy = (drect[1] + drect[3]) // 2
    labs = []
    for i in range(90):
        labs = dev_labels()
        if labs and any(drect[1] + 30 < (r[1] + r[3]) // 2 <
                        drect[3] - 25 for r in labs):
            print(f"{LOG} devmode scroll stop i={i} labs={labs}")
            break
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.08)
        winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
        time.sleep(0.25)
    labs = dev_labels()
    if not labs:
        winutil.close_window(dhwnd)
        return False
    lab = max(labs, key=lambda r: r[0])
    px, py = lab[0] - 24, (lab[1] + lab[3]) // 2
    before = screen_box_mean(px - 9, py - 9, px + 9, py + 9)
    winutil.user32.SetCursorPos(px, py)
    time.sleep(0.2)
    winutil.real_click_screen(px, py)
    time.sleep(1.2)
    after = screen_box_mean(px - 9, py - 9, px + 9, py + 9)
    print(f"{LOG} devmode check @({px},{py}) before={before} "
          f"after={after} lab={lab}")
    toggled = bool(before and after and
                   sum(before) - sum(after) > 40)
    if not toggled:
        print(f"{LOG} devmode: click seemed ineffective")
    winutil.close_window(dhwnd)
    time.sleep(1.2)
    for h2, p2 in winutil.enum_windows():
        if p2 == session.pid and h2 != session.hwnd and \
                winutil.window_class(h2) == "#32770" and \
                winutil.user32.IsWindowVisible(h2):
            winutil.close_window(h2)
            time.sleep(0.6)
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.5)
    c238.switch_to_prepare(session)
    time.sleep(1.2)
    print(f"{LOG} devmode advanced="
          f"{pp.ensure_advanced(session, want=True)} "
          f"st={pp.advanced_on(session)}")
    print(f"{LOG} devmode tab="
          f"{pp.click_tab(session, 'Multimaterial', 'tower')}")
    time.sleep(1.0)
    return toggled


def paint_serpentine(session, blob, tile_pt):
    import cv2
    import numpy as np
    import m4e_mixing_paint as m4e
    from harness import winutil
    img = m4e.viewport_img(session)
    h, w = img.shape[:2]
    if blob:
        cx, cy, bw, bh = blob
        bx0 = max(430, cx - bw // 2 - 8)
        bx1 = min(w - 8, cx + bw // 2 + 8)
        by0 = max(70, cy - bh // 2 - 8)
        by1 = min(h - 8, cy + bh // 2 + 8)
    else:
        bx0, by0, bx1, by1 = 1110, 480, 1235, 585
    sub = img[by0:by1, bx0:bx1].astype(int)
    spread = sub.max(axis=2) - sub.min(axis=2)
    mask = spread > 30
    row_bounds = {}
    for yy in range(by0, by1):
        cols = np.where(mask[yy - by0, :])[0]
        if len(cols):
            row_bounds[yy] = (int(cols.min()) + bx0,
                              int(cols.max()) + bx0)
    if not row_bounds:
        print(f"{LOG} paint mask empty")
        return False
    ymin, ymax = min(row_bounds), max(row_bounds)
    rows = []
    prev = None
    for yy in range(ymin, ymax + 1):
        if yy in row_bounds:
            prev = row_bounds[yy]
            edges = (prev[0] + 1, prev[1] - 1)
            if edges[1] < edges[0]:
                mid = (prev[0] + prev[1]) // 2
                edges = (mid, mid)
            rows.append((yy, edges[0], edges[1]))
        elif prev is not None:
            edges = (prev[0] + 1, prev[1] - 1)
            if edges[1] < edges[0]:
                mid = (prev[0] + prev[1]) // 2
                edges = (mid, mid)
            rows.append((yy, edges[0], edges[1]))
    # pick a start point solidly inside the widest row
    si = max(range(len(rows)), key=lambda i: (rows[i][2] - rows[i][1],
                                              -abs(rows[i][0] - cy)))
    ystart, xa0, xb0 = rows[si]
    xmid = (xa0 + xb0) // 2
    rowmask = mask[ystart - by0, :]
    for off in range(0, max(2, (xb0 - xa0) // 2), 1):
        for cand in (xmid, xmid - off, xmid + off):
            if 0 <= cand - bx0 < len(rowmask) and rowmask[cand - bx0]:
                xmid = cand
                break
        else:
            continue
        break
    print(f"{LOG} paint rows={len(rows)} y={ymin}..{ymax} "
          f"start=({xmid},{ystart}) si={si}")

    def seg_xs(i):
        _yy, a, b = rows[i]
        xs = list(range(a, b + 1, 2))
        if not xs or xs[-1] != b:
            xs.append(b)
        return xs

    # stroke 1: start row right half + all rows above
    up = [(xmid, ystart)]
    xs = [x for x in seg_xs(si) if x > xmid]
    up.extend((x, ystart) for x in xs)
    side = 1
    for i in range(si - 1, -1, -1):
        xs = seg_xs(i)
        if side == 1:
            xs = list(reversed(xs))
        up.extend((x, rows[i][0]) for x in xs)
        side = -side
    # stroke 2: start row left half + all rows below
    down = [(xmid, ystart)]
    xs = [x for x in seg_xs(si) if x < xmid]
    xs.reverse()
    down.extend((x, ystart) for x in xs)
    side = -1
    for i in range(si + 1, len(rows)):
        xs = seg_xs(i)
        if side == 1:
            xs = list(reversed(xs))
        down.extend((x, rows[i][0]) for x in xs)
        side = -side

    def run_drag(pts, label):
        sx, sy = m4e.client(session, *pts[0])
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(1.0)
        winutil.user32.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.12)
        t0 = time.monotonic()
        for x, yy in pts:
            sx, sy = m4e.client(session, x, yy)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.03)
        time.sleep(0.10)
        winutil.user32.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(0.8)
        print(f"{LOG} paint {label} pts={len(pts)} "
              f"in {time.monotonic() - t0:.1f}s")

    # select color tile once
    t1, t2 = m4e.client(session, *tile_pt)
    winutil.user32.SetCursorPos(t1, t2)
    time.sleep(0.25)
    winutil.real_click_screen(t1, t2)
    time.sleep(1.0)
    run_drag(up, "up")
    run_drag(down, "down")
    return True


def parse_full(txt):
    from collections import defaultdict
    KEYS = ("enable_prime_tower", "prime_tower_width", "prime_volume",
            "prime_tower_brim_width", "prime_tower_brim_chamfer",
            "wipe_tower_wall_type", "wipe_tower_no_sparse_layers",
            "wipe_tower_cone_angle", "wipe_tower_filament",
            "wipe_tower_x", "wipe_tower_y",
            "wipe_tower_extra_rib_length", "wipe_tower_rib_width",
            "wipe_tower_fillet_wall", "wipe_tower_internal_ribs",
            "wipe_tower_max_bridging_distance",
            "wipe_tower_purge_lines_spacing",
            "wipe_tower_extra_flow", "wipe_tower_max_speed",
            "filament_colour", "filament_settings_id", "filament_type")
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = __import__("re").match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    cur_type = "Unknown"
    cur_z = 0.0
    section = ""
    x = y = None
    cur_tool = None
    in_layer = False
    first_lc = False
    tc_layers = set()
    layers = defaultdict(lambda: {"wall": [], "purge": [], "unload": [],
                                  "model_box": []})
    tools_by_layer = defaultdict(set)
    model_xy = []
    used_raw = None
    m = __import__("re").search(r"^;\s*filament used \[g\]\s*=\s*(.*)$",
                                txt, __import__("re").M)
    if m:
        used_raw = m.group(1).strip()
    used = None
    if used_raw:
        vals = [float(v) for v in __import__("re").split(r"[, ]+", used_raw)
                if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    for raw in txt.splitlines():
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            in_layer = True
            first_lc = True
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = round(float(s[3:]), 3)
            except ValueError:
                pass
            section = ""
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            section = ""
            continue
        if first_lc:
            mt = __import__("re").match(r"^T(\d+)\b", s)
            if mt:
                cur_tool = int(mt.group(1))
                if cur_z > 0:
                    tc_layers.add(cur_z)
                continue
        if cur_type == "Prime tower":
            if s.startswith("; CP TOOLCHANGE UNLOAD"):
                section = "unload"
                continue
            if s.startswith("; CP TOOLCHANGE WIPE"):
                section = "purge"
                continue
            if s.startswith("; CP TOOLCHANGE END"):
                section = "aftertc"
                continue
            if s.startswith("; WIPE_TOWER_START"):
                section = "wall"
                continue
            if s.startswith("; WIPE_TOWER_END"):
                section = "done"
                continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        x_prev, y_prev = x, y
        rest = s[3:]
        mf = __import__("re").search(r"\bX(-?[0-9.]+)", rest)
        my = __import__("re").search(r"\bY(-?[0-9.]+)", rest)
        me = __import__("re").search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mf.group(1)) if mf else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        lseg = __import__("math").hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and lseg > 1e-6:
            if cur_type == "Prime tower":
                if section in ("wall", "purge", "unload"):
                    layers[cur_z][section].append(
                        (x_prev, y_prev, nx, ny, lseg, e))
            elif cur_tool is not None:
                tools_by_layer[cur_z].add(cur_tool)
                model_xy.append((min(x, nx), max(x, nx),
                                 min(y, ny), max(y, ny)))
        x, y = nx, ny
    tower_layers = {z: v for z, v in layers.items()
                    if v["wall"] or v["purge"] or v["unload"]}
    return dict(echo=echo, echo_all=echo_all, used=used,
                used_raw=used_raw, tc_layers=tc_layers,
                tower_layers=tower_layers, layers=layers,
                tools_by_layer=tools_by_layer, model_xy=model_xy)


def summarize(g):
    import statistics
    tl = g["tower_layers"]
    zs = sorted(tl)
    print(f"{LOG} echo={g['echo']}")
    extra = {k: v for k, v in g["echo_all"].items()
             if any(q in k for q in ("prime", "wipe", "rib", "brim",
                                     "filament_colour", "filament_type"))}
    print(f"{LOG} echo_filtered={extra}")
    print(f"{LOG} used={g['used']} raw={g['used_raw']!r} "
          f"tc_layers={len(g['tc_layers'])} tower_layers={len(tl)}")
    if not zs:
        print(f"{LOG} NO TOWER")
        return
    print(f"{LOG} tc range="
          f"{(min(g['tc_layers']) if g['tc_layers'] else None)}.."
          f"{(max(g['tc_layers']) if g['tc_layers'] else None)} "
          f"tower z={zs[0]}..{zs[-1]}")
    print(f"{LOG} tower_subset_tc="
          f"{set(zs) <= g['tc_layers']} "
          f"extra_tower={sorted(set(zs) - g['tc_layers'])[:12]} "
          f"extra_tc={sorted(g['tc_layers'] - set(zs))[:12]}")
    # 2-tool model layers
    mt = sorted(z for z, t in g["tools_by_layer"].items() if len(t) > 1)
    print(f"{LOG} model 2-tool layers={len(mt)} "
          f"range={(mt[0] if mt else None)}..{(mt[-1] if mt else None)}")

    def bbox(segs):
        xs = [q[0] for q in segs] + [q[2] for q in segs]
        ys = [q[1] for q in segs] + [q[3] for q in segs]
        return min(xs), max(xs), min(ys), max(ys)

    def stats(z, sec):
        segs = tl[z][sec]
        if not segs:
            return None
        x0, x1, y0, y1 = bbox(segs)
        return dict(n=len(segs), len=sum(q[4] for q in segs),
                    vol=sum(q[5] for q in segs) * 2.40528,
                    w=x1 - x0, h=y1 - y0,
                    bbox=(round(x0, 2), round(x1, 2),
                          round(y0, 2), round(y1, 2)))
    print(f"{LOG} first layers:")
    for z in zs[:7]:
        ws = stats(z, "wall")
        ps = stats(z, "purge")
        print(f"{LOG}  z={z} wall={ws} purge={ps}")
    purge_vols = [stats(z, "purge")["vol"] for z in zs
                  if stats(z, "purge")]
    if purge_vols:
        print(f"{LOG} purge vol median={statistics.median(purge_vols):.2f} "
              f"min={min(purge_vols):.2f} max={max(purge_vols):.2f} "
              f"n={len(purge_vols)}")
    # steady taper fit
    first_z = zs[0]
    pts = []
    for z in zs:
        if z < first_z + 1.4:
            continue
        ws = stats(z, "wall")
        if ws:
            pts.append((z, ws["w"], ws["h"]))
    if len(pts) >= 6:
        n = len(pts)
        zm = sum(p[0] for p in pts) / n
        for idx, label in ((1, "wx"), (2, "wy")):
            vm = sum(p[idx] for p in pts) / n
            num = sum((p[0] - zm) * (p[idx] - vm) for p in pts)
            den = sum((p[0] - zm) ** 2 for p in pts)
            print(f"{LOG} slope {label}={num/den:.4f} mm/mm "
                  f"n={n}")
    # rib solidity on middle steady layer
    midz = None
    for z in zs:
        if z >= first_z + 1.4 and stats(z, "wall") and \
                len(tl[z]["wall"]) > 100:
            midz = z
            if z > zs[len(zs) // 2]:
                break
    if midz is not None:
        segs = tl[midz]["wall"]
        pts_path = [(segs[0][0], segs[0][1])] + \
                   [(q[2], q[3]) for q in segs]
        A = 0.0
        for (ax, ay), (bx, by) in zip(pts_path, pts_path[1:]):
            A += ax * by - bx * ay
        area = abs(A) / 2.0

        def hull(points):
            p = sorted(set((round(px, 3), round(py, 3))
                           for px, py in points))
            def cross(o, a, b):
                return ((a[0] - o[0]) * (b[1] - o[1]) -
                        (a[1] - o[1]) * (b[0] - o[0]))
            lo = []
            for q in p:
                while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
                    lo.pop()
                lo.append(q)
            up = []
            for q in reversed(p):
                while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0:
                    up.pop()
                up.append(q)
            return lo[:-1] + up[:-1]
        h = hull(pts_path)
        HA = 0.0
        for (ax, ay), (bx, by) in zip(h, h[1:] + h[:1]):
            HA += ax * by - bx * ay
        hA = abs(HA) / 2.0
        cx = sum(px for px, py in pts_path) / len(pts_path)
        cy = sum(py for px, py in pts_path) / len(pts_path)
        # bbox center radial profile
        x0, x1, y0, y1 = bbox(segs)
        ccx, ccy = (x0 + x1) / 2, (y0 + y1) / 2
        rad = [__import__("math").hypot(px - ccx, py - ccy)
               for px, py in pts_path]
        print(f"{LOG} rib midz={midz} nseg={len(segs)} area={area:.1f} "
              f"hull_area={hA:.1f} solidity={area/hA:.3f} "
              f"r_min={min(rad):.2f} r_max={max(rad):.2f} "
              f"r_ratio={min(rad)/max(rad):.3f}")
    # model bbox / collision gap
    if g["model_xy"]:
        mx0 = min(q[0] for q in g["model_xy"])
        mx1 = max(q[1] for q in g["model_xy"])
        my0 = min(q[2] for q in g["model_xy"])
        my1 = max(q[3] for q in g["model_xy"])
        allwall = [q for z in zs for q in tl[z]["wall"]]
        tx0, tx1, ty0, ty1 = bbox(allwall)
        dx = max(tx0 - mx1, mx0 - tx1, 0.0)
        dy = max(ty0 - my1, my0 - ty1, 0.0)
        print(f"{LOG} tower_bbox=({tx0:.2f},{tx1:.2f},{ty0:.2f},{ty1:.2f}) "
              f"model_bbox=({mx0:.2f},{mx1:.2f},{my0:.2f},{my1:.2f}) "
              f"gap=({dx:.2f},{dy:.2f}) overlap_xy="
              f"{not (tx1 < mx0 or mx1 < tx0 or ty1 < my0 or my1 < ty0)}")


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import m8_common as m8
    import probe_283_calib as c283
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe283_combo_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        info = m7.object_info_text(session)
        print(f"{LOG} selected pt={pt} info={info[:100]!r}")
        if pt is None:
            return 1
        pal_ok, px = m8x_193.open_paint_gizmo(session)
        print(f"{LOG} pal_ok={pal_ok} slot_x={px}")
        if not pal_ok:
            return 1
        tiles = m8x_193.palette_tile_points(session)
        target = (174, 193, 0)   # BGR of slot2 #00C1AE
        best = None
        for tpt in tiles:
            col = m8x_193.region_rgb(session, tpt, r=3)
            d = m8x_193.rgb_dist(col, target) if col else 1e9
            print(f"{LOG} tile {tpt} rgb={col} dist={d:.1f}")
            if best is None or d < best[1]:
                best = (tpt, d, col)
        if best is None:
            return 1
        blob = m8x_193.blob_at(session, pt)
        print(f"{LOG} blob={blob} chosen_tile={best[0]}")
        paint_serpentine(session, blob, best[0])
        try:
            import cv2
            img = __import__("m4e_mixing_paint",
                             fromlist=["viewport_img"]).viewport_img(session)
            cv2.imwrite(str(ART / "p283combo_painted.png"), img)
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} paint shot err {exc!r}")
        m8x_193.close_paint_gizmo(session, px)
        time.sleep(1.0)
        # 2.5.0 "No sparse layers" pre-slice clearance needs the model hull
        # > 72.3mm (toolhead radius) away from the default prime tower.
        # Move the model +X via Move gizmo Position X (default ~135 -> 175).
        try:
            moved = m7.op_gizmo_field(
                session, lambda t: "move" in t, "position", 0, "175")
            print(f"{LOG} move_object={moved}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} move_object err {exc!r}")
        time.sleep(1.0)
        ok_dev = enable_developer_mode(session)
        print(f"{LOG} devmode ok={ok_dev}")
        if not ok_dev:
            return 1
        # No sparse layers (hidden until Developer mode, default OFF)
        ok_ns, b_ns, a_ns, nstxt = c283.set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            True, "no_sparse")
        print(f"{LOG} no_sparse ok={ok_ns} {b_ns}->{a_ns} row={nstxt!r}")
        time.sleep(1.2)
        # Prime volume 45 -> 40 (Enable/Width/Brim/Wall type/cone/filament
        # stay at their default target values; echo verifies them all)
        ok_pv, old_pv, new_pv, pvtxt = c283.set_float_row(
            session, lambda t: "volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.2)
        # Width/Brim/Wall type/cone/filament/rib stay at their default target
        # values; echo verifies them (re-selecting the same wall type combo
        # resets Extra rib length to 0, so do not touch it here).
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(ART / "p283combo_mm.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} mm shot err {exc!r}")
        if c283.slice_export(session, g1, "combo"):
            txt = g1.read_text(errors="replace")
            g = parse_full(txt)
            summarize(g)
            print(f"{LOG} used_filaments={m8.used_filaments(g1.read_bytes())}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
