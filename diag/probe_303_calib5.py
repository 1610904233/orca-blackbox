#!/usr/bin/env python3
# probe_303_calib5.py — cuboid 60x20x20, Dovetail Count3 Gap5:
# 1) find valid Depth/Width (warning-free, Perform enabled, preview not salmon)
# 2) detect colored grabbers (red/green/blue/magenta) and drag each; log state
# 3) verify reset-cutting-plane icon and Cut position Z box input.
import sys, time, re, math
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p303e]"
WM_CHAR = 0x0102
DEPTH_BOX = (1402, 266)
WIDTH_BOX = (1402, 293)
GAP_BOX = (1430, 453)
Z_BOX = (1356, 197)
Z_RESET = (1400, 197)
PLUS_BTN = (1454, 423)


def parse_num(tokens):
    for t in tokens:
        s = re.sub(r"[^0-9.]", "", t)
        if re.fullmatch(r"\d+\.\d+", s):
            return float(s)
    for t in tokens:
        d = re.sub(r"\D", "", t)
        if len(d) >= 3:
            return float(d) / 100.0
    for t in tokens:
        d = re.sub(r"\D", "", t)
        if d:
            return float(d)
    return None


def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = HERE / "tests" / "models" / "cuboid_60x20x20.stl"
    out_dir = Path(args.datadir).parent
    s = boot_session(args, model=args.model)
    try:
        m7.ensure_maximized(s); time.sleep(1.0)

        def shot(name):
            sw, sh, buf = winutil.screen_grab()
            img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4), cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir / name), img)
            return img

        def pwords(img):
            ws = mdu.ocr_words_img(img[100:760, 1150:1700], scale=2, psm=6)
            return [(w[0], w[1] + 1150, w[2] + 100) for w in ws]

        def ocr_num(img, box, scale=4, psm=7):
            x0, y0, x1, y1 = box
            ws = mdu.ocr_words_img(img[y0:y1, x0:x1], scale=scale, psm=psm)
            toks = [w[0] for w in ws]
            return parse_num(toks), toks

        def read_zpos(img):
            for t, x, y in pwords(img):
                if 178 <= y <= 212:
                    s2 = re.sub(r"[^0-9.]", "", t)
                    if re.fullmatch(r"\d+\.\d+", s2):
                        return float(s2)
            return None

        def read_count(img):
            for t, x, y in pwords(img):
                if t.lower().startswith("count"):
                    for t2, x2, y2 in pwords(img):
                        if x2 > x and abs(y2 - y) < 18:
                            m = re.search(r"\d+", t2)
                            if m:
                                v = int(float(m.group(0)))
                                if 1 <= v <= 20:
                                    return v
            return None

        def state(img, tag=""):
            depth, _ = ocr_num(img, (1366, 250, 1442, 283))
            width, _ = ocr_num(img, (1366, 280, 1442, 312))
            gap, _ = ocr_num(img, (1404, 438, 1478, 470))
            spacing, _ = ocr_num(img, (1270, 468, 1400, 502))
            zpos = read_zpos(img)
            cnt = read_count(img)
            toks = [w[0].lower() for w in pwords(img)]
            warn = any(("warning" in t or "invalid" in t) for t in toks)
            # Perform cut button text darkness (valid=enabled has dark text sum<300)
            reg = img[630:662, 1265:1356].astype(int)
            ssum = reg.sum(axis=2)
            dark = int((ssum < 300).sum())
            # preview colors in viewport
            b = img[:, :, 0].astype(int); g = img[:, :, 1].astype(int); r = img[:, :, 2].astype(int)
            mask = np.zeros(r.shape, bool); mask[110:930, 450:1210] = True
            salmon = int(((r > 200) & (g > 100) & (g < 220) & (b > 100) & (b < 220) & (r > g + 30) & (r > b + 30) & mask).sum())
            cyan = int(((r < 120) & (g > 150) & (b > 150) & mask).sum())
            st = dict(depth=depth, width=width, gap=gap, spacing=spacing, zpos=zpos,
                      count=cnt, warn=warn, perf_dark=dark, salmon=salmon, cyan=cyan)
            print(f"{LOG} STATE[{tag}] {st}")
            return st

        def click(x, y, hold=100, wait=0.8):
            winutil.user32.SetCursorPos(x, y); time.sleep(0.2)
            winutil.real_click_screen(x, y, hold_ms=hold); time.sleep(wait)

        def type_single(x, y, ch, reader, target, tol=0.05, tries=3, tag="", wait=0.5):
            canvas = winutil.deepest_child_at(s.hwnd, x, y)
            val = None
            for i in range(tries):
                winutil.force_set_foreground(s.hwnd); time.sleep(0.25)
                winutil.user32.SetCursorPos(x, y); time.sleep(0.2)
                winutil.real_click_screen(x, y, hold_ms=70); time.sleep(0.08)
                winutil.real_click_screen(x, y, hold_ms=70)
                winutil._send_msg(canvas, WM_CHAR, ord(ch), 0); time.sleep(wait)
                val = reader()
                print(f"{LOG} {tag} attempt{i} typed='{ch}' read={val}")
                if val is not None and abs(val - target) <= tol:
                    return True, val
            return False, val

        def blob_detect(img):
            x0, y0, x1, y1 = 430, 110, 1210, 930
            sub = img[y0:y1, x0:x1]
            specs = {
                'red': ((0, 0, 150), (100, 100, 255)),
                'green': ((0, 150, 0), (100, 255, 100)),
                'blue': ((150, 0, 0), (255, 100, 100)),
                'magenta': ((150, 0, 150), (255, 110, 255)),
            }
            out = {}
            for name, (lo, hi) in specs.items():
                m = cv2.inRange(sub, np.array(lo, np.uint8), np.array(hi, np.uint8))
                n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
                comps = []
                for i in range(1, n):
                    a = int(stats[i, cv2.CC_STAT_AREA])
                    if a < 20:
                        continue
                    x, y, w, h = [int(v) for v in stats[i, :4]]
                    comps.append(dict(area=a, cx=float(cent[i][0] + x0), cy=float(cent[i][1] + y0),
                                      x=x + x0, y=y + y0, w=w, h=h))
                comps.sort(key=lambda c: -c['area'])
                out[name] = comps
            return out

        def fmt_blobs(bl):
            lines = []
            for k, cs in bl.items():
                if cs:
                    lines.append(f"{k}=" + ", ".join(f"[a={c['area']} c=({c['cx']:.0f},{c['cy']:.0f}) b=({c['x']},{c['y']},{c['w']}x{c['h']})]" for c in cs[:5]))
            return " | ".join(lines)

        def drag(x0, y0, dx, dy, steps=14):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(int(x0), int(y0)); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.1)
            for i in range(1, steps + 1):
                winutil.user32.SetCursorPos(int(x0 + dx * i / steps), int(y0 + dy * i / steps))
                time.sleep(0.05)
            time.sleep(0.1)
            winutil.user32.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(1.0)

        def view_diff(a, b):
            ra = a[110:930, 450:1210].astype(int); rb = b[110:930, 450:1210].astype(int)
            return float(np.abs(ra - rb).mean())

        # ---------- open Cut -> Dovetail ----------
        dlg = c296.open_prefs(s)
        if dlg:
            c296.toggle_devmode(s, dlg)
        time.sleep(1.0)
        pt = m7.select_object_strict(s); print(f"{LOG} select={pt}")
        click(1218, 84, 120, 2.0)
        click(1383, 136, 150, 0.8)
        click(1390, 192, 150, 1.5)
        for _ in range(2):
            click(*PLUS_BTN, hold=130, wait=0.9)
        img = shot("probe303e_init.png"); state(img, "init")

        # ---------- set Depth=6, Width=6 via boxes, fallback width slider ----------
        canvas_ok = True

        def r_depth():
            im = shot("probe303e_tmp.png")
            return ocr_num(im, (1366, 250, 1442, 283))[0]

        def r_width():
            im = shot("probe303e_tmp.png")
            return ocr_num(im, (1366, 280, 1442, 312))[0]

        ok_d, v_d = type_single(*DEPTH_BOX, '6', r_depth, 6.0, tag="Depth")
        print(f"{LOG} depth ok={ok_d} v={v_d}")
        ok_w, v_w = type_single(*WIDTH_BOX, '6', r_width, 6.0, tries=2, tag="Width")
        print(f"{LOG} width typed ok={ok_w} v={v_w}")
        if not ok_w:
            for x in (1347, 1355, 1360, 1338, 1342):
                click(x, 293, hold=120, wait=1.0)
                v_w = r_width()
                print(f"{LOG} width slider x={x} read={v_w}")
                if v_w is not None and 4.5 <= v_w <= 9.0:
                    ok_w = True
                    break

        img = shot("probe303e_mid.png"); st_mid = state(img, "mid")
        v_d = st_mid["depth"] or v_d or 0.0
        v_w = st_mid["width"] or v_w or 0.0
        exp_lower = v_w + 2.0 * v_d / math.tan(math.radians(60.0))

        def r_gap():
            im = shot("probe303e_tmp.png")
            sp, _ = ocr_num(im, (1270, 468, 1400, 502))
            if sp is not None:
                return round(sp - exp_lower, 2)
            gp, _ = ocr_num(im, (1404, 438, 1478, 470))
            return gp

        ok_g, v_g = type_single(*GAP_BOX, '5', r_gap, 5.0, tag="Gap")
        print(f"{LOG} gap ok={ok_g} v={v_g} exp_lower={exp_lower:.2f}")
        # commit edit by clicking a blank panel spot
        click(1585, 540, hold=60, wait=0.8)
        img = shot("probe303e_valid.png"); st0 = state(img, "valid")
        baseline = img
        blob0 = blob_detect(img)
        print(f"{LOG} BLOBS0: {fmt_blobs(blob0)}")

        # ---------- reset-cutting-plane icon probe ----------
        click(*Z_RESET, hold=100, wait=1.2)
        img = shot("probe303e_after_reset_icon.png"); st_rst = state(img, "after_reset_icon")
        print(f"{LOG} reset_icon diff={view_diff(baseline, img):.2f}")

        def recover_setup():
            im = shot("probe303e_tmp.png")
            st = state(im, "recover_pre")
            if st["depth"] is None or abs(st["depth"] - 6.0) > 0.1:
                type_single(*DEPTH_BOX, '6', r_depth, 6.0, tag="DepthR")
            if st["width"] is None or not (4.5 <= st["width"] <= 9.0):
                type_single(*WIDTH_BOX, '6', r_width, 6.0, tries=2, tag="WidthR")
            if st["count"] != 3:
                for _ in range(max(0, 3 - (st["count"] or 0))):
                    click(*PLUS_BTN, hold=130, wait=0.9)
            if st["gap"] is None or abs(st["gap"] - 5.0) > 0.1:
                type_single(*GAP_BOX, '5', r_gap, 5.0, tag="GapR")
                click(1585, 540, hold=60, wait=0.8)
            return state(shot("probe303e_tmp.png"), "recover_post")

        # if reset changed params, recover
        if (st_rst["depth"] is None or abs(st_rst["depth"] - 6.0) > 0.1
                or st_rst["width"] is None or not (4.5 <= st_rst["width"] <= 9.0)
                or st_rst["count"] != 3 or st_rst["gap"] is None
                or abs(st_rst["gap"] - 5.0) > 0.1 or st_rst["warn"]):
            print(f"{LOG} reset changed params or invalid -> recover")
            st_rst = recover_setup()
        if not st_rst["warn"] and st_rst["perf_dark"] > 10:
            baseline = shot("probe303e_valid2.png")
            blob0 = blob_detect(baseline)
            print(f"{LOG} BLOBS_after_reset: {fmt_blobs(blob0)}")

        # helper: pick gizmo center = bbox center of red+green comps
        def gizmo_center(bl):
            pts = []
            for k in ('red', 'green'):
                for c in bl.get(k, []):
                    pts.append(c)
            if not pts:
                return None
            x0 = min(c['x'] for c in pts); y0 = min(c['y'] for c in pts)
            x1 = max(c['x'] + c['w'] for c in pts); y1 = max(c['y'] + c['h'] for c in pts)
            return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)

        def pick_dir(bl, color, want_sign=None):
            """return (comp, unit vector outward from center) for the biggest/closest comp."""
            C = gizmo_center(bl)
            if C is None:
                return None, None
            cs = bl.get(color, [])
            if not cs:
                return None, None
            c = max(cs, key=lambda z: z['area'])
            vx, vy = c['cx'] - C[0], c['cy'] - C[1]
            n = math.hypot(vx, vy) or 1.0
            return c, (vx / n, vy / n)

        def drag_and_restore(tag, color, dist=16, manual_vec=None):
            bl = blob_detect(shot("probe303e_tmp.png"))
            if manual_vec is None:
                comp, u = pick_dir(bl, color)
                if comp is None:
                    print(f"{LOG} {tag}: no {color} handle ({fmt_blobs(bl)})")
                    return
                dx, dy = u[0] * dist, u[1] * dist
                cx, cy = comp['cx'], comp['cy']
            else:
                C = gizmo_center(bl)
                if color == 'center':
                    if C is None:
                        print(f"{LOG} {tag}: no center")
                        return
                    cx, cy = C
                else:
                    comp, u = pick_dir(bl, color)
                    if comp is None:
                        print(f"{LOG} {tag}: no {color} handle")
                        return
                    cx, cy = comp['cx'], comp['cy']
                dx, dy = manual_vec
            im_before = shot(f"probe303e_{tag}_before.png")
            st_b = state(im_before, tag + "_before")
            print(f"{LOG} {tag}: drag from ({cx:.1f},{cy:.1f}) by ({dx:.1f},{dy:.1f}) color={color}")
            drag(cx, cy, dx, dy)
            im_after = shot(f"probe303e_{tag}_after.png")
            st_a = state(im_after, tag + "_after")
            print(f"{LOG} {tag}: diff_after={view_diff(im_before, im_after):.2f} "
                  f"zpos {st_b['zpos']}->{st_a['zpos']} warn {st_b['warn']}->{st_a['warn']} "
                  f"salmon {st_b['salmon']}->{st_a['salmon']} cyan {st_b['cyan']}->{st_a['cyan']}")
            # restore attempt: re-detect matching handle, drag back
            bl2 = blob_detect(shot("probe303e_tmp.png"))
            C2 = gizmo_center(bl2)
            rcomp = None
            if manual_vec is not None and color == 'center':
                if C2 is not None:
                    rcomp = dict(cx=C2[0], cy=C2[1])
            else:
                cs = bl2.get(color, [])
                if cs and C2 is not None:
                    # match by screen position closest to moved original
                    exp_x, exp_y = cx + dx, cy + dy
                    cs2 = sorted(cs, key=lambda z: (z['cx'] - exp_x) ** 2 + (z['cy'] - exp_y) ** 2)
                    rcomp = cs2[0]
                    if math.hypot(rcomp['cx'] - exp_x, rcomp['cy'] - exp_y) > 40:
                        # fallback: same direction from new center
                        vx, vy = dx, dy
                        n = math.hypot(vx, vy) or 1.0
                        cs3 = sorted(cs, key=lambda z: -((z['cx'] - C2[0]) * vx + (z['cy'] - C2[1]) * vy) / (n * (math.hypot(z['cx'] - C2[0], z['cy'] - C2[1]) or 1)))
                        rcomp = cs3[0]
            if rcomp is not None:
                drag(rcomp['cx'], rcomp['cy'], -dx, -dy)
                im_rest = shot(f"probe303e_{tag}_restored.png")
                st_rest = state(im_rest, tag + "_restored")
                print(f"{LOG} {tag}: restore diff_vs_base={view_diff(baseline, im_rest):.2f} "
                      f"zpos={st_rest['zpos']} warn={st_rest['warn']} "
                      f"salmon={st_rest['salmon']} cyan={st_rest['cyan']}")
                if st_rest["warn"] or st_rest["perf_dark"] <= 10:
                    print(f"{LOG} {tag}: restore invalid -> click reset icon")
                    click(*Z_RESET, hold=100, wait=1.2)
                    st2 = recover_setup()
                    print(f"{LOG} {tag}: after reset-recover {st2}")
                    baseline = shot(f"probe303e_{tag}_base_after_recover.png")
            else:
                print(f"{LOG} {tag}: could not locate handle to restore")

        # ---------- drag tests ----------
        drag_and_restore("redX", "red", dist=16)
        drag_and_restore("greenY", "green", dist=16)
        drag_and_restore("center_up", "center", manual_vec=(0, -16))
        drag_and_restore("center_right", "center", manual_vec=(16, 0))
        drag_and_restore("magenta", "magenta", manual_vec=(0, -16))

        # ---------- Z box single char input ----------
        bl = blob_detect(shot("probe303e_tmp.png"))
        print(f"{LOG} pre-Z blobs: {fmt_blobs(bl)}")

        def r_z():
            im = shot("probe303e_tmp.png")
            return read_zpos(im)

        ok_z, v_z = type_single(*Z_BOX, '8', r_z, 8.0, tries=3, tag="Zpos", wait=0.6)
        print(f"{LOG} Z box type ok={ok_z} v={v_z}")
        im_z8 = shot("probe303e_z8.png")
        st_z8 = state(im_z8, "z8")
        # restore via reset icon
        click(*Z_RESET, hold=100, wait=1.2)
        im_zr = shot("probe303e_z_reset.png")
        st_zr = state(im_zr, "z_reset")
        print(f"{LOG} z_reset diff_vs_base={view_diff(baseline, im_zr):.2f}")

        # final blobs for coordinate record
        print(f"{LOG} FINAL blobs: {fmt_blobs(blob_detect(im_zr))}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")


if __name__ == "__main__":
    raise SystemExit(main())
