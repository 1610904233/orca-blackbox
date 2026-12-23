#!/usr/bin/env python3
# probe_303_calib6.py — cuboid 60x20x20 Dovetail Count3 Gap5:
#  - fixed setup (Depth/Width/Gap commit + zpos OCR)
#  - hover tooltips for red/green/center/white-sphere handles
#  - Z box single-char input + reset icon semantics
#  - drag white sphere / center ball / red & green cones, record zpos+preview+warning
import sys, time, re, math
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p303f]"
WM_CHAR = 0x0102
DEPTH_BOX = (1402, 266)
WIDTH_BOX = (1402, 293)
GAP_BOX = (1430, 453)
Z_BOX = (1356, 197)
Z_RESET = (1400, 197)
PLUS_BTN = (1454, 423)
BLANK = (1585, 540)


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
            v, toks = ocr_num(img, (1334, 184, 1380, 212), scale=4, psm=7)
            return v

        def read_count(img):
            ws = pwords(img)
            for i, (t, x, y) in enumerate(ws):
                if t.lower().startswith("count"):
                    for t2, x2, y2 in ws:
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
            reg = img[630:662, 1265:1356].astype(int)
            dark = int((reg.sum(axis=2) < 300).sum())
            b = img[:, :, 0].astype(int); g = img[:, :, 1].astype(int); r = img[:, :, 2].astype(int)
            mask = np.zeros(r.shape, bool); mask[110:930, 450:1210] = True
            salmon = int(((r > 200) & (g > 100) & (g < 220) & (b > 100) & (b < 220) & (r > g + 30) & (r > b + 30) & mask).sum())
            cyan = int(((r < 120) & (g > 150) & (b > 150) & mask).sum())
            st = dict(depth=depth, width=width, gap=gap, spacing=spacing, zpos=zpos,
                      count=cnt, warn=warn, perf_dark=dark, salmon=salmon, cyan=cyan)
            print(f"{LOG} STATE[{tag}] {st}")
            return st

        def click(x, y, hold=100, wait=0.8):
            winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
            winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)

        def send_box_chars(x, y, chars):
            """double-click hold70 gap80 then immediately WM_CHAR (no shot/sleep in between)."""
            canvas = winutil.deepest_child_at(s.hwnd, x, y)
            winutil.force_set_foreground(s.hwnd); time.sleep(0.25)
            winutil.user32.SetCursorPos(x, y); time.sleep(0.2)
            winutil.real_click_screen(x, y, hold_ms=70); time.sleep(0.08)
            winutil.real_click_screen(x, y, hold_ms=70)
            for ch in chars:
                winutil._send_msg(canvas, WM_CHAR, ord(ch), 0)

        def commit():
            click(*BLANK, hold=60, wait=0.6)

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

        def cluster_blobs(bl):
            allc = [(k, c) for k in ('red', 'green') for c in bl.get(k, [])
                    if c['area'] >= 25 and c['y'] < 680]
            if not allc:
                return []
            seed = max(allc, key=lambda kc: kc[1]['area'])
            return [(k, c) for k, c in allc
                    if math.hypot(c['cx'] - seed[1]['cx'], c['cy'] - seed[1]['cy']) < 70]

        def cluster_center(cl):
            if not cl:
                return None
            xs0 = [c['x'] for _, c in cl]; ys0 = [c['y'] for _, c in cl]
            xs1 = [c['x'] + c['w'] for _, c in cl]; ys1 = [c['y'] + c['h'] for _, c in cl]
            return ((min(xs0) + max(xs1)) / 2.0, (min(ys0) + max(ys1)) / 2.0)

        def white_point(img, C):
            if C is None:
                return None
            x0 = int(C[0] + 8); x1 = min(1212, int(C[0] + 50))
            y0 = int(C[1] + 8); y1 = int(C[1] + 60)
            reg = img[y0:y1, x0:x1].astype(int)
            mn = reg.min(axis=2); mx = reg.max(axis=2)
            m = (mn > 150) & ((mx - mn) < 45)
            ys, xs = np.where(m)
            if len(xs) < 40:
                return None
            return (float(xs.mean() + x0), float(ys.mean() + y0))

        def view_diff(a, b):
            ra = a[110:930, 450:1210].astype(int); rb = b[110:930, 450:1210].astype(int)
            return float(np.abs(ra - rb).mean())

        def drag(x0, y0, dx, dy, steps=16, mid_name=None):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(int(x0), int(y0)); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.1)
            for i in range(1, steps + 1):
                winutil.user32.SetCursorPos(int(x0 + dx * i / steps), int(y0 + dy * i / steps))
                time.sleep(0.05)
            time.sleep(0.3)
            if mid_name:
                shot(mid_name)
            winutil.user32.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(1.0)

        def hover_words(x, y, tag):
            winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(1.4)
            im = shot(f"probe303e6_hover_{tag}.png")
            x0 = max(0, int(x) - 260); x1 = min(1920, int(x) + 380)
            y0 = max(0, int(y) - 150); y1 = min(1080, int(y) + 150)
            ws = mdu.ocr_words_img(im[y0:y1, x0:x1], scale=2, psm=6)
            toks = [w[0] for w in ws]
            kw = [t for t in toks if any(k in t.lower() for k in
                  ('cut', 'plane', '°', 'rotate', 'move', 'flip', 'drag', 'x:', 'y:', 'z:', 'reset'))]
            print(f"{LOG} hover[{tag}] @({x:.0f},{y:.0f}) kw={kw} all={toks[:25]}")
            winutil.user32.SetCursorPos(700, 400); time.sleep(0.5)
            return kw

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

        def rdepth():
            return ocr_num(shot("probe303e6_tmp.png"), (1366, 250, 1442, 283))[0]

        def rwidth():
            return ocr_num(shot("probe303e6_tmp.png"), (1366, 280, 1442, 312))[0]

        # Depth = 6
        for i in range(3):
            send_box_chars(*DEPTH_BOX, '6'); commit()
            v = rdepth(); print(f"{LOG} depth try{i} -> {v}")
            if v is not None and abs(v - 6.0) <= 0.05:
                break
        # Width = 6 via typing (commit!), fallback slider
        ok_w = False
        for i in range(2):
            send_box_chars(*WIDTH_BOX, '6'); commit()
            v = rwidth(); print(f"{LOG} width type try{i} -> {v}")
            if v is not None and abs(v - 6.0) <= 0.05:
                ok_w = True; break
        if not ok_w:
            for x in (1347, 1350, 1344, 1355):
                click(x, 293, hold=120, wait=1.0)
                v = rwidth()
                print(f"{LOG} width slider x={x} -> {v}")
                if v is not None and 5.0 <= v <= 9.0:
                    ok_w = True; break
        img = shot("probe303e6_mid.png"); stm = state(img, "mid")
        v_d = stm["depth"] or 0.0; v_w = stm["width"] or 0.0
        exp_lower = v_w + 2.0 * v_d / math.tan(math.radians(60.0))

        def rgap():
            im = shot("probe303e6_tmp.png")
            sp, _ = ocr_num(im, (1270, 468, 1400, 502))
            if sp is not None:
                return round(sp - exp_lower, 2)
            gp, _ = ocr_num(im, (1404, 438, 1478, 470))
            return gp

        for i in range(3):
            send_box_chars(*GAP_BOX, '5'); commit()
            v = rgap(); print(f"{LOG} gap try{i} -> {v}")
            if v is not None and abs(v - 5.0) <= 0.05:
                break
        commit()
        img_valid = shot("probe303e6_valid.png")
        st0 = state(img_valid, "valid")
        baseline = img_valid
        bl = blob_detect(img_valid)
        cl = cluster_blobs(bl)
        C = cluster_center(cl)
        W = white_point(img_valid, C)
        print(f"{LOG} cluster=" + ", ".join(f"{k}[a={c['area']} c=({c['cx']:.0f},{c['cy']:.0f})]" for k, c in cl))
        print(f"{LOG} C={C} W={W}")

        # ---------- hover tooltips ----------
        if C is not None:
            hover_words(C[0], C[1], "center")
        for k, c in cl:
            hover_words(c['cx'], c['cy'], f"{k}_{int(c['cx'])}_{int(c['cy'])}")
        if W is not None:
            hover_words(W[0], W[1], "white")
            hover_words(W[0] + 25, W[1] + 12, "plane_surface")

        # ---------- Z box + reset icon ----------
        im0 = shot("probe303e6_prez.png"); st_prez = state(im0, "prez")
        send_box_chars(*Z_BOX, '8'); time.sleep(0.5)
        im_t = shot("probe303e6_zt.png"); print(f"{LOG} z edited raw zpos={read_zpos(im_t)}")
        commit()
        im_z8 = shot("probe303e6_z8.png"); st_z8 = state(im_z8, "z8")
        print(f"{LOG} Zdiff={view_diff(baseline, im_z8):.2f}")
        # try reset icon
        click(*Z_RESET, hold=100, wait=1.2)
        im_zr = shot("probe303e6_zreset.png"); st_zr = state(im_zr, "zreset")
        print(f"{LOG} zreset diff_base={view_diff(baseline, im_zr):.2f}")
        if st_zr["zpos"] is not None and abs(st_zr["zpos"] - 10.0) > 0.1:
            print(f"{LOG} reset icon failed to restore Z; try typing '1','0'")
            send_box_chars(*Z_BOX, '10'); commit()
            im_zr2 = shot("probe303e6_zreset2.png"); st_zr = state(im_zr2, "zreset2")
            baseline = im_zr2

        def reset_plane(tag):
            click(*Z_RESET, hold=100, wait=1.2)
            im = shot(f"probe303e6_{tag}_reset.png")
            st = state(im, f"{tag}_reset")
            return im, st

        def test_drag(tag, point, vec, mid=False):
            nonlocal baseline
            im_b = shot(f"probe303e6_{tag}_before.png"); st_b = state(im_b, tag + "_before")
            print(f"{LOG} {tag}: drag @({point[0]:.1f},{point[1]:.1f}) by ({vec[0]},{vec[1]})")
            drag(point[0], point[1], vec[0], vec[1],
                 mid_name=(f"probe303e6_{tag}_mid.png" if mid else None))
            im_a = shot(f"probe303e6_{tag}_after.png"); st_a = state(im_a, tag + "_after")
            print(f"{LOG} {tag}: diff={view_diff(im_b, im_a):.2f} zpos {st_b['zpos']}->{st_a['zpos']} "
                  f"warn {st_b['warn']}->{st_a['warn']} salmon {st_b['salmon']}->{st_a['salmon']} "
                  f"cyan {st_b['cyan']}->{st_a['cyan']}")
            if mid:
                mid_img = cv2.imread(str(out_dir / f"probe303e6_{tag}_mid.png"))
                ws = mdu.ocr_words_img(mid_img[450:720, 900:1450], scale=2, psm=6)
                toks_m = [w[0] for w in ws]
                kw_m = [t for t in toks_m if any(k in t.lower() for k in
                        ('°', 'x:', 'y:', 'z:', 'cut', 'plane', 'rotate', 'move'))]
                print(f"{LOG} {tag} mid kw={kw_m} all={toks_m[:30]}")
            im_r, st_r = reset_plane(tag)
            print(f"{LOG} {tag}: after reset zpos={st_r['zpos']} warn={st_r['warn']} "
                  f"perf={st_r['perf_dark']} salmon={st_r['salmon']} cyan={st_r['cyan']} "
                  f"diff_base={view_diff(baseline, im_r):.2f}")
            return st_a, st_r

        # ---------- white sphere drags ----------
        if W is not None:
            test_drag("w_up", W, (0, -25))
            test_drag("w_right", W, (25, 0))
            test_drag("w_down", W, (0, 25))

        # ---------- center ball drag ----------
        if C is not None:
            test_drag("c_up", C, (0, -25))
            test_drag("c_right", C, (25, 0))

        # ---------- red / green cones (rotation?) ----------
        if C is not None and cl:
            for color in ('red', 'green'):
                comps = [c for k, c in cl if k == color]
                if not comps:
                    continue
                c = max(comps, key=lambda z: z['area'])
                vx, vy = c['cx'] - C[0], c['cy'] - C[1]
                n = math.hypot(vx, vy) or 1.0
                vec = (round(vx / n * 25), round(vy / n * 25))
                test_drag(f"cone_{color}", (c['cx'], c['cy']), vec, mid=True)

        # final state/blobs
        im_end = shot("probe303e6_end.png"); state(im_end, "end")
        cl_end = cluster_blobs(blob_detect(im_end))
        print(f"{LOG} end cluster=" + ", ".join(f"{k}[a={c['area']} c=({c['cx']:.0f},{c['cy']:.0f})]" for k, c in cl_end))
        return 0
    finally:
        s.close(); print(f"{LOG} closed")


if __name__ == "__main__":
    raise SystemExit(main())
