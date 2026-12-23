#!/usr/bin/env python3
# probe_303_calib7.py — cuboid 60x20x20 Dovetail Count3 Gap5 (Depth5 Width6):
#  - locate CutPlaneXMove grabber by hover scan along local +/-X
#  - small drag calibration (validity, gizmo center shift)
#  - Z move drag on gray ball (Cut position Z readout)
#  - Groove Angle=1 -> locate CutPlaneYMove, drag; restore angle 0
#  - final: X offset + Perform cut -> save 3mf for cross-section check
import sys, time, re, math
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p303g]"
WM_CHAR = 0x0102
DEPTH_BOX = (1402, 266)
WIDTH_BOX = (1402, 293)
GROOVE_ANGLE_BOX = (1403, 356)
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
    import m8x_241_auto_orient as c241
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

        def shot(name=None):
            sw, sh, buf = winutil.screen_grab()
            img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4), cv2.COLOR_BGRA2BGR)
            if name:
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

        def read_zpos(img, dbg=False):
            for box in ((1334, 184, 1380, 212), (1330, 182, 1384, 214)):
                for psm in (7, 6):
                    x0, y0, x1, y1 = box
                    ws = mdu.ocr_words_img(img[y0:y1, x0:x1], scale=4, psm=psm)
                    toks = [w[0] for w in ws]
                    v = parse_num(toks)
                    if dbg:
                        print(f"{LOG} zocr box={box} psm={psm} toks={toks} v={v}")
                    if v is not None:
                        return v
            return None

        def read_count(img):
            ws = pwords(img)
            for t, x, y in ws:
                if t.lower().startswith("count"):
                    for t2, x2, y2 in ws:
                        if x2 > x and abs(y2 - y) < 18:
                            m = re.search(r"\d+", t2)
                            if m:
                                v = int(float(m.group(0)))
                                if 1 <= v <= 20:
                                    return v
            return None

        def state(img, tag="", dbg_z=False):
            depth, _ = ocr_num(img, (1366, 250, 1442, 283))
            width, _ = ocr_num(img, (1366, 280, 1442, 312))
            gang, _ = ocr_num(img, (1366, 344, 1442, 368))
            gap, _ = ocr_num(img, (1404, 438, 1478, 470))
            spacing, _ = ocr_num(img, (1270, 468, 1400, 502))
            zpos = read_zpos(img, dbg=dbg_z)
            cnt = read_count(img)
            toks = [w[0].lower() for w in pwords(img)]
            warn = any(("warning" in t or "invalid" in t) for t in toks)
            reg = img[630:662, 1265:1356].astype(int)
            dark = int((reg.sum(axis=2) < 300).sum())
            b = img[:, :, 0].astype(int); g = img[:, :, 1].astype(int); r = img[:, :, 2].astype(int)
            mask = np.zeros(r.shape, bool); mask[110:930, 450:1210] = True
            salmon = int(((r > 200) & (g > 100) & (g < 220) & (b > 100) & (b < 220) & (r > g + 30) & (r > b + 30) & mask).sum())
            cyan = int(((r < 120) & (g > 150) & (b > 150) & mask).sum())
            st = dict(depth=depth, width=width, gang=gang, gap=gap, spacing=spacing, zpos=zpos,
                      count=cnt, warn=warn, perf_dark=dark, salmon=salmon, cyan=cyan)
            print(f"{LOG} STATE[{tag}] {st}")
            return st

        def click(x, y, hold=100, wait=0.8):
            winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
            winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)

        def send_box_chars(x, y, chars):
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

        def pair_dir(cl, color):
            comps = [c for k, c in cl if k == color]
            if len(comps) < 2:
                return None
            comps = sorted(comps, key=lambda c: -c['area'])[:2]
            vx = comps[0]['cx'] - comps[1]['cx']; vy = comps[0]['cy'] - comps[1]['cy']
            n = math.hypot(vx, vy) or 1.0
            return (vx / n, vy / n)

        def box_diff(a, b, x, y, half=34):
            x0 = max(455, int(x) - half); x1 = min(1210, int(x) + half)
            y0 = max(115, int(y) - half); y1 = min(925, int(y) + half)
            if x1 <= x0 or y1 <= y0:
                return 0.0
            return float(np.abs(a[y0:y1, x0:x1].astype(int) - b[y0:y1, x0:x1].astype(int)).sum())

        def count_red(img, x, y, half=34):
            x0 = max(0, int(x) - half); x1 = min(img.shape[1], int(x) + half)
            y0 = max(0, int(y) - half); y1 = min(img.shape[0], int(y) + half)
            sub = img[y0:y1, x0:x1].astype(int)
            r = sub[:, :, 2]; g = sub[:, :, 1]; b = sub[:, :, 0]
            return int(((r > 150) & (g < 100) & (b < 110)).sum())

        def count_green(img, x, y, half=34):
            x0 = max(0, int(x) - half); x1 = min(img.shape[1], int(x) + half)
            y0 = max(0, int(y) - half); y1 = min(img.shape[0], int(y) + half)
            sub = img[y0:y1, x0:x1].astype(int)
            r = sub[:, :, 2]; g = sub[:, :, 1]; b = sub[:, :, 0]
            return int(((g > 150) & (r < 130) & (b < 120)).sum())

        def hover_scan(tag, base, P0, u, dists):
            res = []
            for sign in (1, -1):
                for d in dists:
                    x = P0[0] + sign * d * u[0]; y = P0[1] + sign * d * u[1]
                    if not (460 < x < 1205 and 118 < y < 925):
                        continue
                    winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.35)
                    im = shot()
                    bd = box_diff(base, im, x, y)
                    rr = count_red(im, x, y) - count_red(base, x, y)
                    rg = count_green(im, x, y) - count_green(base, x, y)
                    res.append((sign * d, int(x), int(y), round(bd), rr, rg))
                    if bd > 150:
                        cv2.imwrite(str(out_dir / f"probe303g_hover_{tag}_{sign}_{d}.png"), im)
                    winutil.user32.SetCursorPos(700, 300); time.sleep(0.12)
            print(f"{LOG} scan[{tag}] P0=({P0[0]:.0f},{P0[1]:.0f}) u=({u[0]:.2f},{u[1]:.2f}) -> {res}")
            best = max(res, key=lambda z: z[3]) if res else None
            return res, best

        def drag(x0, y0, dx, dy, steps=6):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(int(x0), int(y0)); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.1)
            for i in range(1, steps + 1):
                winutil.user32.SetCursorPos(int(round(x0 + dx * i / steps)), int(round(y0 + dy * i / steps)))
                time.sleep(0.05)
            time.sleep(0.1)
            winutil.user32.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(1.0)
            winutil.user32.SetCursorPos(700, 300); time.sleep(0.25)

        def view_diff(a, b, region=(450, 110, 1210, 930)):
            x0, y0, x1, y1 = region
            return float(np.abs(a[y0:y1, x0:x1].astype(int) - b[y0:y1, x0:x1].astype(int)).mean())

        # ---------- setup ----------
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
            return ocr_num(shot(), (1366, 250, 1442, 283))[0]

        def rwidth():
            return ocr_num(shot(), (1366, 280, 1442, 312))[0]

        for i in range(3):
            send_box_chars(*DEPTH_BOX, '5'); commit()
            v = rdepth(); print(f"{LOG} depth try{i} -> {v}")
            if v is not None and abs(v - 5.0) <= 0.05:
                break
        for i in range(3):
            send_box_chars(*WIDTH_BOX, '6'); commit()
            v = rwidth(); print(f"{LOG} width try{i} -> {v}")
            if v is not None and abs(v - 6.0) <= 0.05:
                break
        img = shot(); stm = state(img, "mid")
        v_d = stm["depth"] or 5.0; v_w = stm["width"] or 6.0
        exp_lower = v_w + 2.0 * v_d / math.tan(math.radians(60.0))

        def rgap():
            im = shot()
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
        winutil.user32.SetCursorPos(700, 300); time.sleep(0.4)
        base = shot("probe303g_valid.png")
        st0 = state(base, "valid", dbg_z=True)
        bl = blob_detect(base); cl = cluster_blobs(bl); C = cluster_center(cl)
        ux = pair_dir(cl, 'green'); uy = pair_dir(cl, 'red')
        print(f"{LOG} C={C} ux={ux} uy={uy}")
        print(f"{LOG} cluster=" + ", ".join(f"{k}[a={c['area']} c=({c['cx']:.0f},{c['cy']:.0f})]" for k, c in cl))
        # plane origin on screen: gray ball C is at +connection_len local Z above plane center
        P0 = (C[0], C[1] + 11.5) if C else None
        print(f"{LOG} P0={P0}")

        # ---------- hover scan for XMove (along local X) ----------
        dists = [4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34]
        best_x = None
        if ux and P0:
            res_x, best_x = hover_scan("xmove", base, P0, ux, dists)
            print(f"{LOG} best xmove={best_x}")

        # ---------- drag XMove small, measure center shift & validity ----------
        Hx = None
        if best_x and best_x[3] >= 100:
            Hx = (best_x[1], best_x[2]); sx = 1 if best_x[0] > 0 else -1
            print(f"{LOG} XMove hit=({Hx[0]},{Hx[1]}) sign={sx}")
            C0 = cluster_center(cluster_blobs(blob_detect(shot())))
            drag(Hx[0], Hx[1], 4 * sx * ux[0], 4 * sx * ux[1], steps=4)
            ima = shot("probe303g_xdrag.png"); sta = state(ima, "xdrag")
            cl2 = cluster_blobs(blob_detect(ima)); C1 = cluster_center(cl2)
            print(f"{LOG} xdrag C0={C0} C1={C1}")
            if C0 and C1:
                dpx = (C1[0] - C0[0]) * ux[0] + (C1[1] - C0[1]) * ux[1]
                print(f"{LOG} xdrag shift_px_alongX={dpx:.2f} diff={view_diff(base, ima):.2f}")
            # reset plane
            click(*Z_RESET, hold=100, wait=1.2)
            imr = shot("probe303g_xreset.png"); str_ = state(imr, "xreset")
            print(f"{LOG} xreset diff_base={view_diff(base, imr):.2f}")
            base = imr
        else:
            print(f"{LOG} XMove hover not found (best={best_x})")

        # ---------- Z move drag on gray ball C ----------
        if C:
            drag(C[0], C[1], 0, -5, steps=5)
            imz = shot("probe303g_zdrag.png"); stz = state(imz, "zdrag", dbg_z=True)
            print(f"{LOG} zdrag diff={view_diff(base, imz):.2f}")
            click(*Z_RESET, hold=100, wait=1.2)
            imzr = shot("probe303g_zreset.png"); stzr = state(imzr, "zreset", dbg_z=True)
            print(f"{LOG} zreset diff_base={view_diff(base, imzr):.2f}")

        # ---------- Groove Angle=1 -> YMove existence ----------
        def read_gang():
            im = shot()
            v, toks = ocr_num(im, (1370, 344, 1440, 368), scale=4, psm=7)
            return v

        send_box_chars(*GROOVE_ANGLE_BOX, '1'); commit()
        print(f"{LOG} groove angle typed -> {read_gang()}")
        winutil.user32.SetCursorPos(700, 300); time.sleep(0.4)
        img_ang = shot("probe303g_ang1.png"); st_ang = state(img_ang, "ang1")
        if uy and P0:
            res_y, best_y = hover_scan("ymove", img_ang, P0, uy, dists)
            print(f"{LOG} best ymove={best_y}")
            Hy = None
            if best_y and best_y[3] >= 100:
                Hy = (best_y[1], best_y[2]); sy = 1 if best_y[0] > 0 else -1
                print(f"{LOG} YMove hit=({Hy[0]},{Hy[1]}) sign={sy}")
                drag(Hy[0], Hy[1], 4 * sy * uy[0], 4 * sy * uy[1], steps=4)
                imy = shot("probe303g_ydrag.png"); sty = state(imy, "ydrag")
                print(f"{LOG} ydrag diff={view_diff(img_ang, imy):.2f}")
                click(*Z_RESET, hold=100, wait=1.2)
                imyr = shot("probe303g_yreset.png"); styr = state(imyr, "yreset")
                print(f"{LOG} yreset diff_base_ang={view_diff(img_ang, imyr):.2f}")
        # restore Groove Angle 0
        send_box_chars(*GROOVE_ANGLE_BOX, '0'); commit()
        print(f"{LOG} groove angle back -> {read_gang()}")
        winutil.user32.SetCursorPos(700, 300); time.sleep(0.4)
        base2 = shot("probe303g_ang0.png"); st_a0 = state(base2, "ang0")
        print(f"{LOG} ang0 diff_vs_base={view_diff(base, base2):.2f}")

        # ---------- final: X offset + Perform cut + save 3mf ----------
        p3 = out_dir / "probe303g_cut.3mf"
        if Hx is not None:
            drag(Hx[0], Hx[1], 4 * sx * ux[0], 4 * sx * ux[1], steps=4)
            imf = shot("probe303g_offset_beforecut.png"); stf = state(imf, "offset_beforecut")
            ws = pwords(imf)
            perf = next((w for w in ws if w[0].lower().startswith("perform")), None)
            print(f"{LOG} offset state={stf} perf={perf}")
            if perf and not stf["warn"] and stf["perf_dark"] > 10:
                px, py = int(perf[1] + 35), int(perf[2] + 5)
                click(px, py, hold=150, wait=5.0)
                info = m7.object_info_text(s)
                print(f"{LOG} after cut info={info[:160]!r}")
                cv2.imwrite(str(out_dir / "probe303g_after_cut.png"), shot())
                ok_save = c241.save_project(s, p3)
                size = p3.stat().st_size if p3.exists() else 0
                print(f"{LOG} save3mf={ok_save} size={size} path={p3}")
            else:
                print(f"{LOG} skip cut (invalid or no perform)")
        else:
            print(f"{LOG} no XMove handle -> skip final cut")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")


if __name__ == "__main__":
    raise SystemExit(main())
