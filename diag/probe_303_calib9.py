#!/usr/bin/env python3
# probe_303_calib9.py — cuboid 60x20x20 Dovetail Count3 Gap5:
#  locate true CutPlaneXMove / CutPlaneYMove grabbers (outer white arrows, ~28px from P0)
#  verify translation (Build Volume stays 20/20), drag 4px, Perform cut + handle info dialog, save 3mf
import sys, time, re, math
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p303i]"
WM_CHAR = 0x0102
DEPTH_BOX = (1402, 266)
WIDTH_BOX = (1402, 293)
GROOVE_ANGLE_BOX = (1403, 356)
GROOVE_ANGLE_RESET = (1456, 356)
GAP_BOX = (1430, 453)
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
    import pytesseract
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, export_util, mix_dialog_util as mdu  # noqa: F401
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

        def ocr_tokens(img, box, scale=4, psm=7, pad=16):
            x0, y0, x1, y1 = box
            c = img[y0:y1, x0:x1]
            c = cv2.copyMakeBorder(c, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            big = cv2.resize(c, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            data = pytesseract.image_to_data(big, config=f"-l eng --psm {psm}",
                                             output_type=pytesseract.Output.DICT)
            return [t.strip() for t in data["text"] if t.strip()]

        def num_ocr(img, box, scale=4, psm=7):
            toks = ocr_tokens(img, box, scale, psm)
            return parse_num(toks), toks

        def pwords(img):
            ws = mdu.ocr_words_img(img[100:760, 1150:1700], scale=2, psm=6)
            return [(w[0], w[1] + 1150, w[2] + 100) for w in ws]

        def read_build(img):
            toks = ocr_tokens(img, (1303, 128, 1615, 160), scale=2, psm=7, pad=10)
            nums = [float(x) for x in toks if re.fullmatch(r"\d+(\.\d+)?", x)]
            return toks, nums

        def state(img, tag=""):
            depth, _ = num_ocr(img, (1368, 248, 1438, 278))
            width, _ = num_ocr(img, (1368, 278, 1438, 308))
            gang, _ = num_ocr(img, (1368, 342, 1438, 370))
            gap, _ = num_ocr(img, (1406, 436, 1476, 468))
            spacing, _ = num_ocr(img, (1270, 468, 1400, 502))
            zpos, _ = num_ocr(img, (1336, 186, 1378, 210))
            cnt, _ = num_ocr(img, (1318, 408, 1408, 436))
            toks = [w[0].lower() for w in pwords(img)]
            warn = any(("warning" in t or "invalid" in t) for t in toks)
            reg = img[630:662, 1265:1356].astype(int)
            dark = int((reg.sum(axis=2) < 300).sum())
            b = img[:, :, 0].astype(int); g = img[:, :, 1].astype(int); r = img[:, :, 2].astype(int)
            mask = np.zeros(r.shape, bool); mask[110:930, 450:1210] = True
            salmon = int(((r > 200) & (g > 100) & (g < 220) & (b > 100) & (b < 220) & (r > g + 30) & (r > b + 30) & mask).sum())
            cyan = int(((r < 120) & (g > 150) & (b > 150) & mask).sum())
            st = dict(depth=depth, width=width, gang=gang, gap=gap, spacing=spacing, zpos=zpos,
                      count=int(cnt) if cnt is not None else None, warn=warn, perf_dark=dark,
                      salmon=salmon, cyan=cyan)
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

        def away():
            winutil.user32.SetCursorPos(700, 300); time.sleep(0.3)

        def blob_detect(img):
            x0, y0, x1, y1 = 430, 110, 1210, 930
            sub = img[y0:y1, x0:x1]
            specs = {'red': ((0, 0, 150), (100, 100, 255)), 'green': ((0, 150, 0), (100, 255, 100))}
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
                    if c['area'] >= 25 and c['y'] < 700]
            if not allc:
                return []
            seed = max(allc, key=lambda kc: kc[1]['area'])
            return [(k, c) for k, c in allc
                    if math.hypot(c['cx'] - seed[1]['cx'], c['cy'] - seed[1]['cy']) < 80]

        def cluster_center(cl):
            if not cl:
                return None
            xs0 = [c['x'] for _, c in cl]; ys0 = [c['y'] for _, c in cl]
            xs1 = [c['x'] + c['w'] for _, c in cl]; ys1 = [c['y'] + c['h'] for _, c in cl]
            return ((min(xs0) + max(xs1)) / 2.0, (min(ys0) + max(ys1)) / 2.0)

        def pair_dir(cl, color):
            comps = sorted([c for k, c in cl if k == color], key=lambda c: -c['area'])[:2]
            if len(comps) < 2:
                return None
            vx = comps[0]['cx'] - comps[1]['cx']; vy = comps[0]['cy'] - comps[1]['cy']
            n = math.hypot(vx, vy) or 1.0
            return (vx / n, vy / n)

        def box_diff(a, b, x, y, half):
            x0 = max(455, int(x) - half); x1 = min(1210, int(x) + half)
            y0 = max(115, int(y) - half); y1 = min(925, int(y) + half)
            if x1 <= x0 or y1 <= y0:
                return 0.0
            return float(np.abs(a[y0:y1, x0:x1].astype(int) - b[y0:y1, x0:x1].astype(int)).sum())

        def count_mask(img, x, y, which, half):
            x0 = max(0, int(x) - half); x1 = min(img.shape[1], int(x) + half)
            y0 = max(0, int(y) - half); y1 = min(img.shape[0], int(y) + half)
            sub = img[y0:y1, x0:x1].astype(int)
            r = sub[:, :, 2]; g = sub[:, :, 1]; b = sub[:, :, 0]
            if which == 'red':
                return int(((r > 150) & (g < 100) & (b < 110)).sum())
            if which == 'green':
                return int(((g > 150) & (r < 130) & (b < 120)).sum())
            return int(((r > 150) & (b > 120) & (g < 100)).sum())

        def scan_handles(tag, base, P0, dirv, C, dists):
            out = []
            for d in dists:
                x = P0[0] + d * dirv[0]; y = P0[1] + d * dirv[1]
                if not (460 < x < 1209 and 118 < y < 925):
                    print(f"{LOG} scan[{tag}] d={d} offscreen ({x:.0f},{y:.0f})")
                    continue
                winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.35)
                im = shot()
                bd = box_diff(base, im, x, y, 16)
                rr = count_mask(im, x, y, 'red', 16) - count_mask(base, x, y, 'red', 16)
                rg = count_mask(im, x, y, 'green', 16) - count_mask(base, x, y, 'green', 16)
                cr = count_mask(im, C[0], C[1], 'red', 22) - count_mask(base, C[0], C[1], 'red', 22)
                cg = count_mask(im, C[0], C[1], 'green', 22) - count_mask(base, C[0], C[1], 'green', 22)
                out.append(dict(d=d, x=int(x), y=int(y), bd=round(bd), rr=rr, rg=rg, cr=cr, cg=cg))
                if bd > 5000:
                    cv2.imwrite(str(out_dir / f"probe303i_hover_{tag}_{d}.png"), im)
                winutil.user32.SetCursorPos(700, 300); time.sleep(0.12)
            away()
            print(f"{LOG} scan[{tag}] " + " | ".join(
                f"d={o['d']} ({o['x']},{o['y']}) bd={o['bd']} rr={o['rr']} rg={o['rg']} cr={o['cr']} cg={o['cg']}" for o in out))
            return out

        def drag(x0, y0, dx, dy, steps=5):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(int(x0), int(y0)); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.1)
            for i in range(1, steps + 1):
                winutil.user32.SetCursorPos(int(round(x0 + dx * i / steps)), int(round(y0 + dy * i / steps)))
                time.sleep(0.05)
            time.sleep(0.1)
            winutil.user32.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(1.0)
            away()

        def view_diff(a, b):
            return float(np.abs(a[110:930, 450:1210].astype(int) - b[110:930, 450:1210].astype(int)).mean())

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
        for i in range(3):
            send_box_chars(*DEPTH_BOX, '5'); commit()
            v = num_ocr(shot(), (1368, 248, 1438, 278))[0]; print(f"{LOG} depth try{i} -> {v}")
            if v is not None and abs(v - 5.0) <= 0.05:
                break
        for i in range(3):
            send_box_chars(*WIDTH_BOX, '6'); commit()
            v = num_ocr(shot(), (1368, 278, 1438, 308))[0]; print(f"{LOG} width try{i} -> {v}")
            if v is not None and abs(v - 6.0) <= 0.05:
                break
        img = shot(); stm = state(img, "mid")
        v_d = stm["depth"] or 5.0; v_w = stm["width"] or 6.0
        exp_lower = v_w + 2.0 * v_d / math.tan(math.radians(60.0))

        def rgap():
            im = shot()
            sp, _ = num_ocr(im, (1270, 468, 1400, 502))
            if sp is not None:
                return round(sp - exp_lower, 2)
            return num_ocr(im, (1406, 436, 1476, 468))[0]

        for i in range(3):
            send_box_chars(*GAP_BOX, '5'); commit()
            v = rgap(); print(f"{LOG} gap try{i} -> {v}")
            if v is not None and abs(v - 5.0) <= 0.05:
                break
        commit(); away()
        base = shot("probe303i_valid.png"); st0 = state(base, "valid")
        bl = blob_detect(base); cl = cluster_blobs(bl); C = cluster_center(cl)
        ux = pair_dir(cl, 'green'); uy = pair_dir(cl, 'red')
        localX = (-ux[0], -ux[1]); localY = (-uy[0], -uy[1])
        P0 = (C[0], C[1] + 11.5)
        print(f"{LOG} C={C} P0={P0} localX={localX} localY={localY}")
        print(f"{LOG} build0={read_build(base)[0]}")

        # ---------- scan outer arrows for XMove ----------
        dists = [20, 23, 26, 29, 32, 35, 38]
        resx = scan_handles("xmove", base, P0, localX, C, dists)
        # XMove hover signature: point box red up (rr>50), center red/green cones hidden (cr<-50, cg<-50)
        cand_x = [o for o in resx if o['rr'] > 50 and o['cr'] < -50 and o['cg'] < -50]
        print(f"{LOG} xmove candidates={cand_x}")

        hitx = None
        if cand_x:
            o = max(cand_x, key=lambda z: z['rr'] - z['cr'])
            hitx = (o['x'], o['y']); hxd = o['d']
            print(f"{LOG} XMove point={hitx} d={hxd}")
            C0 = cluster_center(cluster_blobs(blob_detect(shot())))
            drag(hitx[0], hitx[1], 4 * localX[0], 4 * localX[1], steps=4)
            imx = shot("probe303i_xmove4.png"); stx = state(imx, "xmove4")
            print(f"{LOG} build_after={read_build(imx)[0]}")
            bl2 = blob_detect(imx); cl2 = cluster_blobs(bl2); C1 = cluster_center(cl2)
            if C0 and C1:
                dpx = (C1[0] - C0[0]) * localX[0] + (C1[1] - C0[1]) * localX[1]
                print(f"{LOG} xmove4: C0={C0} C1={C1} shift_px_alongX={dpx:.2f} diff={view_diff(base, imx):.2f}")
            click(*Z_RESET, hold=100, wait=1.2); away()
            imr = shot("probe303i_xreset.png"); strr = state(imr, "xreset")
            print(f"{LOG} xreset diff_base={view_diff(base, imr):.2f}")

        # ---------- Groove Angle=1 -> scan YMove ----------
        send_box_chars(*GROOVE_ANGLE_BOX, '1'); commit(); away()
        ang1 = shot("probe303i_ang1.png"); st_a1 = state(ang1, "ang1")
        resy = scan_handles("ymove", ang1, P0, localY, C, dists)
        cand_y = [o for o in resy if o['rg'] > 50 and o['cr'] < -50 and o['cg'] < -50]
        print(f"{LOG} ymove candidates={cand_y}")
        if cand_y:
            o = max(cand_y, key=lambda z: z['rg'] - z['cr'])
            Hy = (o['x'], o['y'])
            print(f"{LOG} YMove point={Hy} d={o['d']}")
            C0 = cluster_center(cluster_blobs(blob_detect(shot())))
            drag(Hy[0], Hy[1], 4 * localY[0], 4 * localY[1], steps=4)
            imy = shot("probe303i_ymove4.png"); sty = state(imy, "ymove4")
            print(f"{LOG} build_after_y={read_build(imy)[0]}")
            C1 = cluster_center(cluster_blobs(blob_detect(imy)))
            if C0 and C1:
                dpx = (C1[0] - C0[0]) * localY[0] + (C1[1] - C0[1]) * localY[1]
                print(f"{LOG} ymove4: C0={C0} C1={C1} shift_px_alongY={dpx:.2f} diff_ang1={view_diff(ang1, imy):.2f}")
            click(*Z_RESET, hold=100, wait=1.2); away()
            imyr = shot("probe303i_yreset.png"); styr = state(imyr, "yreset")
            print(f"{LOG} yreset diff_ang1={view_diff(ang1, imyr):.2f}")
        click(*GROOVE_ANGLE_RESET, hold=100, wait=0.9); away()
        im0 = shot("probe303i_ang0.png"); st0b = state(im0, "ang0")
        print(f"{LOG} ang0 diff_base={view_diff(base, im0):.2f}")

        # ---------- final: XMove 4px + Perform cut ----------
        p3 = out_dir / "probe303i_cut.3mf"
        if hitx:
            drag(hitx[0], hitx[1], 4 * localX[0], 4 * localX[1], steps=4)
            imf = shot("probe303i_offset.png"); stf = state(imf, "offset")
            print(f"{LOG} build_offset={read_build(imf)[0]}")
            ws = pwords(imf)
            perf = next((w for w in ws if w[0].lower().startswith("perform")), None)
            print(f"{LOG} perf={perf}")
            if perf and not stf["warn"] and stf["perf_dark"] > 10:
                px, py = int(perf[1] + 35), int(perf[2] + 5)
                click(px, py, hold=150, wait=2.5)
                cv2.imwrite(str(out_dir / "probe303i_cut_dialog.png"), shot())
                dlg2 = export_util.wait_toplevel(
                    s.pid, lambda c, t, r: c == "#32770" or "info" in t.lower(), timeout_s=2.5)
                print(f"{LOG} cut dialog={dlg2}")
                if dlg2:
                    kids = export_util._children_texts(dlg2[3])
                    print(f"{LOG} dialog kids={kids}")
                    for t, r, ch in kids:
                        if t.strip().lower() in ("yes", "ok"):
                            cx = (r[0] + r[2]) // 2; cy = (r[1] + r[3]) // 2
                            print(f"{LOG} click dialog '{t}' @({cx},{cy})")
                            click(cx, cy, hold=100, wait=2.0)
                            break
                    time.sleep(4.0)
                info = m7.object_info_text(s)
                print(f"{LOG} after cut info={info[:200]!r}")
                cv2.imwrite(str(out_dir / "probe303i_after_cut.png"), shot())
                ok_save = c241.save_project(s, p3)
                size = p3.stat().st_size if p3.exists() else 0
                print(f"{LOG} save3mf={ok_save} size={size} path={p3}")
            else:
                print(f"{LOG} skip cut (invalid/no perform)")
        else:
            print(f"{LOG} no XMove handle -> skip cut")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")


if __name__ == "__main__":
    raise SystemExit(main())
