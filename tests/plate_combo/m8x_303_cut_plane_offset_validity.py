#!/usr/bin/env python3
# m8x_303_cut_plane_offset_validity.py — 飞书基线 #303（冒烟, P0）
# feishu: baseline#303
# 行文: 导入 60×20×20mm 长方体；Cut 面板 Dovetail，Count=3，Gap=5mm；
#       将切割平面沿榫排列方向（X轴）拖动，使整组榫偏离模型中心但所有榫
#       仍在模型内；观察预览平面颜色和「执行切割」按钮状态；沿Y轴和Z轴
#       再各偏移一次，重复观察；执行切割确认结果正确。
# 预期:
#       1、只要所有榫都完整落在模型范围内，预览平面就不变红、按钮可正常点击。
#       2、整组榫跟随切割平面一起移动，榫之间的相对位置不变。
#       3、三个方向偏移均判定有效，切割结果正确。
#       4、不会出现"榫在模型内却被误判无效"的 bug。
#
# 实测口径（12-23，最新包 orca250_1220_94d7c44）：
#   - 60×20×20 长方体上 Dovetail 默认 Depth/Width=11.11 在 Count=3、Gap=5
#     时放不下（Warning: Cut plane with groove is invalid，Perform 置灰）。
#     标定有效参数：Depth=5.00、Width=6.00、Count=3、Gap=5.00 →
#     Spacing=16.77（= Width + 2*Depth/tan60 + Gap），无 Warning、Perform 可点；
#   - Cut gizmo 手柄语义（源码核对 + 探针实测）：
#     * 红/绿锥形箭头是绕 X/Y 旋转手柄（tooltip X:/Y: °），白球是绕 Z 旋转；
#     * 拖动中心灰球/切割平面沿法线（Z）平移，更新 Cut position Z 框；
#     * Dovetail 模式另有 CutPlaneXMove / CutPlaneYMove 平移手柄（半透明
#       立方体+箭头，渲染在平面外侧 ~26px 处）；YMove 仅在 Groove Angle>0
#       时出现并生效，因此 Y 偏移前把 Groove Angle 设为 1°（Spacing→18.08，
#       仍有效），测完用行尾重置按钮恢复 0°（Spacing→16.77）；
#   - 手柄定位：从红/绿锥对方向得到平面局部 ±X/±Y 屏幕单位向量，平面原点
#     P0≈中心灰球正下方 11.5px；沿局部轴 d=20..32px hover 扫描，XMove 命中
#     特征=指针处红色↑且中心旋转锥隐藏（rr>50, cr<-50, cg<-50），
#     YMove 同理绿色↑（rg>50, cr<-50, cg<-50）；
#   - 偏移标定（保持榫在模型内）：
#     * XMove 拖 4px（沿局部+X 屏幕方向）→ 平移 ~3.0mm；榫组中心 0→+3.0，
#       Spacing 保持 16.77（间距不变）；Build Volume 保持 X60/Y20/Z20（平移
#       非旋转）；预览不变红、Perform 可点；
#     * YMove（Groove Angle=1°）拖 4px（局部+Y）→ Build Volume 仍 20/20，有效；
#     * 中心灰球向上拖 5px → Cut position Z 10.00→~14.9（法线 Z 偏移），
#       仍无 Warning、Perform 可点；重置切割平面图标恢复 Z=10 且像素级复原；
#   - 最终在 X 偏移态点击 Perform cut → 保存 3mf，复用 #302 x_runs 截面法：
#     A/B 两件体积和≈24000（容差间隙≈100mm³），3 榫中心 -13.7/+3.0/+19.8，
#     间距 16.77，切口宽~6.2（窄端）/≈11（深端）=Width+2D/tan60，
#     各深度层 A/B 互补（重叠/空隙≈0）。
#
# 录像: artifacts/shots/m8x_303_cut_plane_offset_validity/m8x_303_cut_plane_offset_validity_run.mp4
import math
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x303]"
NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
CUBOID_STL = HERE / "tests" / "models" / "cuboid_60x20x20.stl"
CUT_SLOT = (1218, 84)
MODE_COMBO = (1383, 136)
DOVETAIL_ROW = (1390, 192)
DEPTH_BOX = (1402, 266)
WIDTH_BOX = (1402, 293)
GROOVE_ANGLE_BOX = (1403, 356)
GROOVE_ANGLE_RESET = (1456, 356)
GAP_BOX = (1430, 453)
Z_RESET = (1400, 197)
PLUS_BTN = (1454, 423)
BLANK = (1585, 540)
WM_CHAR = 0x0102
EXP_DEPTH = 5.0
EXP_WIDTH = 6.0
EXP_GAP = 5.0
EXP_COUNT = 3
EXP_SPACING = EXP_WIDTH + 2.0 * EXP_DEPTH / math.tan(math.radians(60.0)) + EXP_GAP  # 16.77
EXP_WIDE = EXP_WIDTH + 2.0 * EXP_DEPTH / math.tan(math.radians(60.0))  # 11.77
EXP_VOL = 60.0 * 20.0 * 20.0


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


def screen_bgr():
    import cv2, numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    return cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                        cv2.COLOR_BGRA2BGR)


class Ocr:
    def __init__(self):
        import cv2, numpy as np, pytesseract
        from harness import mix_dialog_util as mdu  # noqa: F401 (configures tesseract)
        self.cv2 = cv2
        self.np = np
        self.pytesseract = pytesseract
        self.mdu = mdu

    def tokens(self, img, box, scale=4, psm=7, pad=16):
        x0, y0, x1, y1 = box
        c = img[y0:y1, x0:x1]
        if pad:
            c = self.cv2.copyMakeBorder(c, pad, pad, pad, pad,
                                        self.cv2.BORDER_CONSTANT, value=(255, 255, 255))
        big = self.cv2.resize(c, None, fx=scale, fy=scale,
                              interpolation=self.cv2.INTER_CUBIC)
        data = self.pytesseract.image_to_data(
            big, config=f"-l eng --psm {psm}", output_type=self.pytesseract.Output.DICT)
        return [t.strip() for t in data["text"] if t.strip()]

    def num(self, img, box, scale=4, psm=7):
        toks = self.tokens(img, box, scale, psm)
        return parse_num(toks), toks

    def panel_words(self, img):
        ws = self.mdu.ocr_words_img(img[100:760, 1150:1700], scale=2, psm=6)
        return [(w[0], w[1] + 1150, w[2] + 100) for w in ws]


def read_build(ocr, img):
    toks = ocr.tokens(img, (1215, 152, 1600, 182), scale=2, psm=7, pad=10)
    vals = []
    for t in toks:
        for m in re.findall(r"\d+(?:\.\d+)?", t):
            vals.append(float(m))
            if len(vals) >= 3:
                return vals
    return vals


def read_state(ocr, img, tag=""):
    import numpy as np
    depth, _ = ocr.num(img, (1368, 248, 1438, 278))
    width, _ = ocr.num(img, (1368, 278, 1438, 308))
    gang, _ = ocr.num(img, (1368, 342, 1438, 370))
    gap, _ = ocr.num(img, (1406, 436, 1476, 468))
    spacing, _ = ocr.num(img, (1270, 468, 1400, 502))
    zpos, _ = ocr.num(img, (1336, 186, 1378, 210))
    cnt, _ = ocr.num(img, (1318, 408, 1408, 436))
    toks = [w[0].lower() for w in ocr.panel_words(img)]
    warn = any(("warning" in t or "invalid" in t) for t in toks)
    reg = img[630:662, 1265:1356].astype(int)
    dark = int((reg.sum(axis=2) < 300).sum())  # Perform 可点=深色字
    b = img[:, :, 0].astype(int); g = img[:, :, 1].astype(int); r = img[:, :, 2].astype(int)
    mask = np.zeros(r.shape, bool); mask[110:930, 450:1210] = True
    salmon = int(((r > 200) & (g > 100) & (g < 220) & (b > 100) & (b < 220)
                  & (r > g + 30) & (r > b + 30) & mask).sum())
    cyan = int(((r < 120) & (g > 150) & (b > 150) & mask).sum())
    st = dict(depth=depth, width=width, gang=gang, gap=gap, spacing=spacing,
              zpos=zpos, count=int(cnt) if cnt is not None else None,
              warn=warn, perf_dark=dark, salmon=salmon, cyan=cyan,
              build=read_build(ocr, img))
    print(f"{LOG} STATE[{tag}] {st}")
    return st


def valid_state(st, spacing=None, tol=0.2):
    ok = (not st["warn"] and st["perf_dark"] > 10
          and st["salmon"] < 80 and st["cyan"] > 40)
    if spacing is not None:
        ok = ok and st["spacing"] is not None and abs(st["spacing"] - spacing) <= tol
    return bool(ok)


def handle_click(ocr, session, x, y, hold=100, wait=0.8):
    from harness import winutil
    winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
    winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)


def send_box_chars(ocr, session, x, y, chars):
    from harness import winutil
    canvas = winutil.deepest_child_at(session.hwnd, x, y)
    winutil.force_set_foreground(session.hwnd); time.sleep(0.25)
    winutil.user32.SetCursorPos(x, y); time.sleep(0.2)
    winutil.real_click_screen(x, y, hold_ms=70); time.sleep(0.08)
    winutil.real_click_screen(x, y, hold_ms=70)
    for ch in chars:
        winutil._send_msg(canvas, WM_CHAR, ord(ch), 0)


def commit_click(session):
    handle_click(None, session, *BLANK, hold=60, wait=0.6)


def away():
    from harness import winutil
    winutil.user32.SetCursorPos(700, 300); time.sleep(0.3)


def blob_detect(img):
    import cv2, numpy as np
    x0, y0, x1, y1 = 430, 110, 1210, 930
    sub = img[y0:y1, x0:x1]
    specs = {'red': ((0, 0, 150), (100, 100, 255)),
             'green': ((0, 150, 0), (100, 255, 100))}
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
            comps.append(dict(area=a, cx=float(cent[i][0] + x0),
                              cy=float(cent[i][1] + y0),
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


def scene_geom(img):
    bl = blob_detect(img); cl = cluster_blobs(bl)
    C = cluster_center(cl)
    ux = pair_dir(cl, 'green'); uy = pair_dir(cl, 'red')
    if C is None or ux is None or uy is None:
        return None
    localX = (-ux[0], -ux[1])
    localY = (-uy[0], -uy[1])
    P0 = (C[0], C[1] + 11.5)
    return dict(C=C, localX=localX, localY=localY, P0=P0)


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


def box_diff(a, b, x, y, half=16):
    import numpy as np
    x0 = max(455, int(x) - half); x1 = min(1210, int(x) + half)
    y0 = max(115, int(y) - half); y1 = min(925, int(y) + half)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return float(np.abs(a[y0:y1, x0:x1].astype(int) - b[y0:y1, x0:x1].astype(int)).sum())


def view_diff(a, b):
    import numpy as np
    return float(np.abs(a[110:930, 450:1210].astype(int)
                        - b[110:930, 450:1210].astype(int)).mean())


def find_move_handle(base, geom, dirv, want):
    """Hover-scan along local axis for the outer move-arrow grabber."""
    from harness import winutil
    P0 = geom["P0"]; C = geom["C"]
    cand = []
    for d in (20, 23, 26, 29, 32):
        x = P0[0] + d * dirv[0]; y = P0[1] + d * dirv[1]
        if not (460 < x < 1209 and 118 < y < 925):
            continue
        winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.35)
        im = screen_bgr()
        bd = box_diff(base, im, x, y)
        rr = count_mask(im, x, y, 'red', 16) - count_mask(base, x, y, 'red', 16)
        rg = count_mask(im, x, y, 'green', 16) - count_mask(base, x, y, 'green', 16)
        cr = count_mask(im, C[0], C[1], 'red', 22) - count_mask(base, C[0], C[1], 'red', 22)
        cg = count_mask(im, C[0], C[1], 'green', 22) - count_mask(base, C[0], C[1], 'green', 22)
        cand.append(dict(d=d, x=int(x), y=int(y), bd=round(bd), rr=rr, rg=rg, cr=cr, cg=cg))
        winutil.user32.SetCursorPos(700, 300); time.sleep(0.12)
    away()
    print(f"{LOG} scan[{want}] " + " | ".join(
        f"d={o['d']} ({o['x']},{o['y']}) bd={o['bd']} rr={o['rr']} rg={o['rg']} "
        f"cr={o['cr']} cg={o['cg']}" for o in cand))
    if want == 'red':
        good = [o for o in cand if o['rr'] > 50 and o['cr'] < -50 and o['cg'] < -50]
        if not good:
            return None
        return max(good, key=lambda z: z['rr'] - z['cr'])
    good = [o for o in cand if o['rg'] > 50 and o['cr'] < -50 and o['cg'] < -50]
    if not good:
        return None
    return max(good, key=lambda z: z['rg'] - z['cr'])


def drag(x0, y0, dx, dy, steps=4):
    from harness import winutil
    winutil.user32.SetCursorPos(int(x0), int(y0)); time.sleep(0.25)
    winutil.user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.1)
    for i in range(1, steps + 1):
        winutil.user32.SetCursorPos(int(round(x0 + dx * i / steps)),
                                    int(round(y0 + dy * i / steps)))
        time.sleep(0.05)
    time.sleep(0.1)
    winutil.user32.mouse_event(0x0004, 0, 0, 0, 0); time.sleep(1.0)
    away()


def drag_session(session, x0, y0, dx, dy, steps=4):
    from harness import winutil
    winutil.force_set_foreground(session.hwnd); time.sleep(0.2)
    drag(x0, y0, dx, dy, steps)


def reset_plane(session):
    handle_click(None, session, *Z_RESET, hold=100, wait=1.2)
    away()


def parse_model(name, zf):
    root = ET.fromstring(zf.read(name))
    V = [(float(v.get("x")), float(v.get("y")), float(v.get("z")))
         for v in root.findall(".//m:vertex", NS)]
    T = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3")))
         for t in root.findall(".//m:triangle", NS)]
    return V, T


def mesh_volume(V, T):
    s = 0.0
    for a, b, c in T:
        ax, ay, az = V[a]
        bx, by, bz = V[b]
        cx, cy, cz = V[c]
        s += (ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx)
              + az * (bx * cy - by * cx))
    return s / 6.0


def x_runs(V, T, z, y=0.0, xlim=(-30.001, 30.001), n=1201):
    """Occupancy intervals of solid on line (x, y, z) by +Y ray casting."""
    tris = []
    for ia, ib, ic in T:
        az = V[ia][2]; bz = V[ib][2]; cz = V[ic][2]
        if min(az, bz, cz) - 1e-6 <= z <= max(az, bz, cz) + 1e-6:
            tris.append((V[ia], V[ib], V[ic]))

    def inside(x):
        cnt = 0
        for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in tris:
            v0x, v0z = bx - ax, bz - az
            v1x, v1z = cx - ax, cz - az
            det = v0x * v1z - v0z * v1x
            if abs(det) < 1e-12:
                continue
            px_, pz_ = x - ax, z - az
            u = (px_ * v1z - pz_ * v1x) / det
            v = (v0x * pz_ - v0z * px_) / det
            if u >= -1e-9 and v >= -1e-9 and u + v <= 1 + 1e-9:
                yhit = ay + u * (by - ay) + v * (cy - ay)
                if yhit > y:
                    cnt += 1
        return cnt % 2 == 1

    runs, start, prev, mask = [], None, None, []
    w = (xlim[1] - xlim[0]) / n
    for i in range(n + 1):
        x = xlim[0] + w * i
        o = inside(x)
        mask.append(o)
        if o and start is None:
            start = x
        if not o and start is not None:
            runs.append((start, prev))
            start = None
        prev = x
    if start is not None:
        runs.append((start, prev))
    return runs, mask


def groove_plane_local(V, part_is_a):
    """Local z of the cut plane: parts are 10mm half-height (cut at object mid
    z=10) plus dovetail overlap on the cut side; overlap = height - 10."""
    zmin = min(v[2] for v in V); zmax = max(v[2] for v in V)
    overlap = (zmax - zmin) - 10.0
    if overlap <= 0.2 or overlap > 4.0:
        return None
    return (zmin + overlap) if part_is_a else (zmax - overlap)


def analyze_cut_3mf(path, depth, width):
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        na = next((n for n in names if n.endswith(".model") and "_A_" in n), None)
        nb = next((n for n in names if n.endswith(".model") and "_B_" in n), None)
        if not na or not nb:
            return dict(error=f"no A/B models in {names}")
        VA, TA = parse_model(na, zf)
        VB, TB = parse_model(nb, zf)
    vol_a = abs(mesh_volume(VA, TA)); vol_b = abs(mesh_volume(VB, TB))
    zA = groove_plane_local(VA, True)
    zB = groove_plane_local(VB, False)
    if zA is None or zB is None:
        return dict(error=f"groove plane not found zA={zA} zB={zB}",
                    names=(na, nb), vol_a=vol_a, vol_b=vol_b)
    slices = {}
    for dz in (-2.0, 0.0, 2.0):
        ra, ma = x_runs(VA, TA, zA + dz)
        rb, mb = x_runs(VB, TB, zB + dz)
        both = sum(1 for a, b in zip(ma, mb) if a and b)
        neither = sum(1 for a, b in zip(ma, mb) if not a and not b)
        gaps = [(rb[i][1], rb[i + 1][0]) for i in range(len(rb) - 1)]
        slices[dz] = dict(
            a=ra, b=rb, both=both, neither=neither, n=len(ma),
            a_centers=[(a + b) / 2.0 for a, b in ra],
            a_widths=[b - a for a, b in ra],
            b_gap_centers=[(a + b) / 2.0 for a, b in gaps],
            b_gap_widths=[b - a for a, b in gaps])
    return dict(names=(na, nb), vol_a=vol_a, vol_b=vol_b, zA=zA, zB=zB, slices=slices)


def main() -> int:
    import argparse, cv2
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, export_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = CUBOID_STL
    out_dir = Path(args.datadir).parent
    p3 = out_dir / "m8x_303_cut_offset.3mf"
    ocr = Ocr()
    results = {}
    session = boot_session(args, model=args.model)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)

        def shot(name):
            img = screen_bgr()
            if name:
                cv2.imwrite(str(out_dir / name), img)
            return img

        # ---------- open Cut -> Dovetail (Count=3) ----------
        dlg = c296.open_prefs(session)
        if dlg:
            c296.toggle_devmode(session, dlg)
        time.sleep(1.0)
        pt = m7.select_object_strict(session)
        handle_click(ocr, session, *CUT_SLOT, hold=120, wait=2.0)
        handle_click(ocr, session, *MODE_COMBO, hold=150, wait=0.8)
        handle_click(ocr, session, *DOVETAIL_ROW, hold=150, wait=1.5)
        for _ in range(2):
            handle_click(ocr, session, *PLUS_BTN, hold=130, wait=0.9)

        # Depth=5, Width=6 (typing), Gap=5; commit by clicking blank panel spot
        for i in range(3):
            send_box_chars(ocr, session, *DEPTH_BOX, '5'); commit_click(session)
            v = ocr.num(shot(None), (1368, 248, 1438, 278))[0]
            print(f"{LOG} depth try{i} -> {v}")
            if v is not None and abs(v - EXP_DEPTH) <= 0.05:
                break
        for i in range(3):
            send_box_chars(ocr, session, *WIDTH_BOX, '6'); commit_click(session)
            v = ocr.num(shot(None), (1368, 278, 1438, 308))[0]
            print(f"{LOG} width try{i} -> {v}")
            if v is not None and abs(v - EXP_WIDTH) <= 0.05:
                break

        def gap_reader():
            im = shot(None)
            sp, _ = ocr.num(im, (1270, 468, 1400, 502))
            if sp is not None:
                exp_lower = EXP_WIDTH + 2.0 * EXP_DEPTH / math.tan(math.radians(60.0))
                return round(sp - exp_lower, 2)
            return ocr.num(im, (1406, 436, 1476, 468))[0]

        for i in range(3):
            send_box_chars(ocr, session, *GAP_BOX, '5'); commit_click(session)
            v = gap_reader(); print(f"{LOG} gap try{i} -> {v}")
            if v is not None and abs(v - EXP_GAP) <= 0.05:
                break
        commit_click(session); away()
        base = shot("m8x_303_valid.png"); st0 = read_state(ocr, base, "valid")
        ok_setup = bool(
            st0["depth"] is not None and abs(st0["depth"] - EXP_DEPTH) <= 0.1
            and st0["width"] is not None and abs(st0["width"] - EXP_WIDTH) <= 0.1
            and st0["count"] == EXP_COUNT
            and st0["gap"] is not None and abs(st0["gap"] - EXP_GAP) <= 0.15
            and st0["spacing"] is not None and abs(st0["spacing"] - EXP_SPACING) <= 0.15
            and st0["zpos"] is not None and abs(st0["zpos"] - 10.0) <= 0.1
            and valid_state(st0, EXP_SPACING))
        results["前置：60×20×20长方体 + Dovetail Count=3 Gap=5 有效预览（Depth5/Width6）"] = (
            f"PASS (Depth={st0['depth']}, Width={st0['width']}, Count={st0['count']}, "
            f"Gap={st0['gap']}, Spacing={st0['spacing']}≈{EXP_SPACING:.2f}, Z={st0['zpos']}, "
            f"无Warning/Perform可点/预览非红, select={pt})"
            if ok_setup else f"FAIL (state={st0}, info={m7.object_info_text(session)[:120]!r})")
        if not ok_setup:
            return m7.m7_verdict(results)

        geom = scene_geom(base)
        print(f"{LOG} geom={geom}")
        if geom is None:
            results["X轴偏移"] = "FAIL (gizmo geometry not detected)"
            return m7.m7_verdict(results)
        localX = geom["localX"]; localY = geom["localY"]; P0 = geom["P0"]; C = geom["C"]
        print(f"{LOG} build0={st0['build']}")

        # ---------- X offset: CutPlaneXMove drag 4px along local +X ----------
        hitx = find_move_handle(base, geom, localX, 'red')
        print(f"{LOG} XMove handle={hitx}")
        x_passed = False
        if hitx:
            drag_session(session, hitx["x"], hitx["y"], 4 * localX[0], 4 * localX[1], steps=4)
            imx = shot("m8x_303_xmove.png"); stx = read_state(ocr, imx, "xmove4")
            C1 = cluster_center(cluster_blobs(blob_detect(imx)))
            shift_px = 0.0
            if C1:
                shift_px = (C1[0] - C[0]) * localX[0] + (C1[1] - C[1]) * localX[1]
            bd = stx["build"]
            build_ok = (len(bd) >= 3 and abs(bd[0] - 60) <= 1.0
                        and abs(bd[1] - 20) <= 1.0 and abs(bd[2] - 20) <= 1.0)
            diff_x = view_diff(base, imx)
            x_passed = bool(valid_state(stx, EXP_SPACING)
                            and build_ok and diff_x > 0.05 and shift_px > 1.0
                            and stx["zpos"] is not None and abs(stx["zpos"] - 10.0) <= 0.1)
            results["沿X轴偏移（拖动XMove手柄，整组榫跟随切割平面且仍有效）"] = (
                f"PASS (drag 4px@local+X, 手柄定位d={hitx['d']}px, "
                f"Build={bd}(平移非旋转), 预览diff={diff_x:.2f}, "
                f"gizmo中心沿X移={shift_px:.1f}px, Spacing={stx['spacing']}, "
                f"无Warning/Perform可点/预览非红)"
                if x_passed else
                f"FAIL (hit={hitx}, state={stx}, build_ok={build_ok}, diff={diff_x:.2f}, "
                f"shift_px={shift_px:.1f})")
            reset_plane(session)
            imr = shot("m8x_303_xreset.png"); str_ = read_state(ocr, imr, "xreset")
            results["重置切割平面（X偏移后恢复居中且画面复原）"] = (
                f"PASS (Z={str_['zpos']}, diff_base={view_diff(base, imr):.2f}, "
                f"Spacing={str_['spacing']})"
                if valid_state(str_, EXP_SPACING) and str_["zpos"] is not None
                and abs(str_["zpos"] - 10.0) <= 0.1 and view_diff(base, imr) < 0.05 else
                f"FAIL (state={str_}, diff={view_diff(base, imr):.2f})")
        else:
            results["沿X轴偏移（拖动XMove手柄，整组榫跟随切割平面且仍有效）"] = "FAIL (XMove handle not found)"
            results["重置切割平面（X偏移后恢复居中且画面复原）"] = "FAIL (skipped)"

        # ---------- Y offset: Groove Angle=1 -> CutPlaneYMove drag 4px ----------
        send_box_chars(ocr, session, *GROOVE_ANGLE_BOX, '1'); commit_click(session); away()
        im_ang1 = shot("m8x_303_ang1.png"); st_ang1 = read_state(ocr, im_ang1, "ang1")
        exp_sp_ang1 = 18.08
        if (not st_ang1["warn"] and st_ang1["spacing"] is not None
                and abs(st_ang1["spacing"] - exp_sp_ang1) <= 0.2):
            hity = find_move_handle(im_ang1, geom, localY, 'green')
            print(f"{LOG} YMove handle={hity}")
            if hity:
                drag_session(session, hity["x"], hity["y"], 4 * localY[0], 4 * localY[1], steps=4)
                imy = shot("m8x_303_ymove.png"); sty = read_state(ocr, imy, "ymove4")
                C2 = cluster_center(cluster_blobs(blob_detect(imy)))
                shift_y = 0.0
                if C2:
                    shift_y = (C2[0] - C[0]) * localY[0] + (C2[1] - C[1]) * localY[1]
                bdy = sty["build"]
                build_ok_y = (len(bdy) >= 3 and abs(bdy[0] - 60) <= 1.0
                              and abs(bdy[1] - 20) <= 1.0 and abs(bdy[2] - 20) <= 1.0)
                diff_y = view_diff(im_ang1, imy)
                ok_y = bool(valid_state(sty, exp_sp_ang1, tol=0.25)
                            and build_ok_y and diff_y > 0.03 and shift_y > 1.0)
                results["沿Y轴偏移（Groove Angle=1°启用YMove手柄拖动，整组榫跟随且仍有效）"] = (
                    f"PASS (Groove Angle=1°→Spacing={st_ang1['spacing']}; drag 4px@local+Y, "
                    f"手柄定位d={hity['d']}px, Build={bdy}, 预览diff={diff_y:.2f}, "
                    f"gizmo中心沿Y移={shift_y:.1f}px, Spacing={sty['spacing']}, "
                    f"无Warning/Perform可点/预览非红)"
                    if ok_y else
                    f"FAIL (hit={hity}, state={sty}, build={bdy}, diff={diff_y:.2f}, "
                    f"shift_px={shift_y:.1f})")
                reset_plane(session)
            else:
                results["沿Y轴偏移（Groove Angle=1°启用YMove手柄拖动，整组榫跟随且仍有效）"] = "FAIL (YMove handle not found)"
        else:
            results["沿Y轴偏移（Groove Angle=1°启用YMove手柄拖动，整组榫跟随且仍有效）"] = (
                f"FAIL (Groove Angle=1° preview invalid: {st_ang1})")
        # restore Groove Angle 0
        handle_click(ocr, session, *GROOVE_ANGLE_RESET, hold=100, wait=0.9); away()
        im_ang0 = shot("m8x_303_ang0.png"); st_ang0 = read_state(ocr, im_ang0, "ang0")
        results["恢复 Groove Angle=0（Spacing回到16.77，预览复原）"] = (
            f"PASS (Spacing={st_ang0['spacing']}, diff_base={view_diff(base, im_ang0):.2f})"
            if valid_state(st_ang0, EXP_SPACING) and view_diff(base, im_ang0) < 0.05 else
            f"FAIL (state={st_ang0}, diff={view_diff(base, im_ang0):.2f})")

        # ---------- Z offset: drag center ball up 5px (normal translation) ----------
        drag_session(session, int(C[0]), int(C[1]), 0, -5, steps=5)
        imz = shot("m8x_303_zmove.png"); stz = read_state(ocr, imz, "zmove")
        z_ok = bool(
            valid_state(stz, EXP_SPACING)
            and stz["zpos"] is not None and 11.5 <= stz["zpos"] <= 17.5
            and stz["zpos"] > 10.0 + 1.0)
        results["沿Z轴偏移（拖动中心球沿法线平移，Cut position Z变化且仍有效）"] = (
            f"PASS (Z 10.00→{stz['zpos']}, Spacing={stz['spacing']}, "
            f"Build={stz['build']}, 无Warning/Perform可点/预览非红)"
            if z_ok else f"FAIL (state={stz})")
        reset_plane(session)
        imzr = shot("m8x_303_zreset.png"); stzr = read_state(ocr, imzr, "zreset")
        results["重置切割平面（Z偏移后恢复Z=10且画面复原）"] = (
            f"PASS (Z={stzr['zpos']}, diff_base={view_diff(base, imzr):.2f})"
            if valid_state(stzr, EXP_SPACING) and stzr["zpos"] is not None
            and abs(stzr["zpos"] - 10.0) <= 0.1 and view_diff(base, imzr) < 0.05 else
            f"FAIL (state={stzr}, diff={view_diff(base, imzr):.2f})")

        # ---------- final: X offset -> Perform cut -> save 3mf ----------
        if hitx:
            drag_session(session, hitx["x"], hitx["y"], 4 * localX[0], 4 * localX[1], steps=4)
            imf = shot("m8x_303_offset_beforecut.png"); stf = read_state(ocr, imf, "offset")
            ws = ocr.panel_words(imf)
            perf = next((w for w in ws if w[0].lower().startswith("perform")), None)
            print(f"{LOG} perf={perf} offset_state={stf}")
            cut_ok = False
            if perf and valid_state(stf, EXP_SPACING):
                px, py = int(perf[1] + 35), int(perf[2] + 5)
                handle_click(ocr, session, px, py, hold=150, wait=2.5)
                dlg2 = export_util.wait_toplevel(
                    session.pid, lambda c, t, r: c == "#32770" or "info" in t.lower(),
                    timeout_s=2.5)
                print(f"{LOG} cut dialog={dlg2}")
                if dlg2:
                    kids = export_util._children_texts(dlg2[3])
                    print(f"{LOG} dialog kids={kids}")
                    for t, r, ch in kids:
                        if t.strip().lower() in ("yes", "ok"):
                            handle_click(ocr, session, (r[0] + r[2]) // 2,
                                         (r[1] + r[3]) // 2, hold=100, wait=2.0)
                            break
                    time.sleep(4.0)
                info = m7.object_info_text(session)
                print(f"{LOG} after cut info={info[:200]!r}")
                cv2.imwrite(str(out_dir / "m8x_303_after_cut.png"), shot(None))
                ok_save = c241.save_project(session, p3)
                size = p3.stat().st_size if p3.exists() else 0
                cut_ok = bool(ok_save and size > 10000)
                results["点击Perform cut执行切割（偏移后）"] = (
                    f"PASS (3mf={size} bytes, info={info[:80]!r})" if cut_ok else
                    f"FAIL (save={ok_save}, size={size}, info={info[:80]!r})")
            else:
                results["点击Perform cut执行切割（偏移后）"] = (
                    f"FAIL (perform={perf}, warn={stf['warn']}, perf_dark={stf['perf_dark']})")
            if cut_ok:
                info3 = analyze_cut_3mf(p3, EXP_DEPTH, EXP_WIDTH)
                print(f"{LOG} 3mf info={info3}")
                if "error" in info3:
                    results["切割后生成A/B两件且体积守恒"] = f"FAIL ({info3['error']})"
                    results["切面3榫个数/间距/形状与预览一致（整组随平面偏移且间距不变）"] = "FAIL (3mf error)"
                    results["A榫头与B榫槽互补（各深度层无重叠/空隙）"] = "FAIL (3mf error)"
                else:
                    sum_vol = info3["vol_a"] + info3["vol_b"]
                    names_ok = "_A_" in info3["names"][0] and "_B_" in info3["names"][1]
                    vols_ok = abs(sum_vol - EXP_VOL) / EXP_VOL < 0.01
                    results["切割后生成A/B两件且体积守恒"] = (
                        f"PASS (A={info3['vol_a']:.0f}mm³ B={info3['vol_b']:.0f}mm³ "
                        f"sum={sum_vol:.0f}≈24000, files={info3['names']})"
                        if names_ok and vols_ok else
                        f"FAIL (names={info3['names']}, vols={info3['vol_a']:.1f}/"
                        f"{info3['vol_b']:.1f} sum={sum_vol:.1f})")
                    s0 = info3["slices"][0.0]
                    s_lo = info3["slices"][-2.0]
                    s_hi = info3["slices"][2.0]
                    c = s0["a_centers"]; w = s0["a_widths"]
                    spac = [c[i + 1] - c[i] for i in range(len(c) - 1)]
                    mid_w = (EXP_WIDTH + EXP_WIDE) / 2.0
                    narrow = min(min(s_lo["a_widths"]), min(s_hi["a_widths"])) if s_lo["a_widths"] and s_hi["a_widths"] else None
                    wide = max(max(s_lo["a_widths"]), max(s_hi["a_widths"])) if s_lo["a_widths"] and s_hi["a_widths"] else None
                    shift = c[1] if len(c) == 3 else None
                    geom_ok = bool(
                        len(c) == 3 and len(spac) == 2
                        and all(abs(g - EXP_SPACING) <= 0.3 for g in spac)
                        and abs(spac[0] - spac[1]) <= 0.3
                        and all(abs(x - mid_w) <= 0.8 for x in w)
                        and narrow is not None and 5.3 <= narrow <= 7.4
                        and wide is not None and 10.0 <= wide <= 12.6
                        and (wide - narrow) >= 3.5
                        and shift is not None and 1.5 <= shift <= 4.5
                        and abs(c[0] + c[2] - 2 * c[1]) <= 0.5
                        and s_lo["a_centers"] and all(abs(a - b) <= 0.5 for a, b in zip(s0["a_centers"], s_lo["a_centers"])))
                    results["切面3榫个数/间距/形状与预览一致（整组随平面偏移且间距不变）"] = (
                        f"PASS (3榫中心={[round(x, 2) for x in c]}, 整组偏移Δ={shift:.2f}mm, "
                        f"间距={[round(g, 2) for g in spac]}≈{EXP_SPACING:.2f}, "
                        f"切口宽@plane={[round(x, 2) for x in w]}≈{mid_w:.2f}, "
                        f"窄端≈{narrow:.2f}(Width{EXP_WIDTH}), 深端≈{wide:.2f}"
                        f"(Width+2D/tan60={EXP_WIDE:.2f}))"
                        if geom_ok else
                        f"FAIL (centers={c}, spac={spac}, widths={w}, narrow={narrow}, "
                        f"wide={wide}, shift={shift}, slices={info3['slices']})")
                    comp = []
                    comp_ok = True
                    for dz in (-2.0, 0.0, 2.0):
                        d = info3["slices"][dz]
                        bf = d["both"] / d["n"]; nf = d["neither"] / d["n"]
                        comp.append((dz, round(bf, 3), round(nf, 3)))
                        if bf > 0.02 or nf > 0.02:
                            comp_ok = False
                    # B 槽中心与 A 榫中心一致
                    bc = s0["b_gap_centers"]
                    centers_match = (len(bc) == 3 and all(abs(a - b) <= 0.5 for a, b in zip(c, bc)))
                    results["A榫头与B榫槽互补（各深度层无重叠/空隙）"] = (
                        f"PASS (A/B采样重叠/空隙: {comp}; B槽中心={[round(x, 2) for x in bc]})"
                        if comp_ok and centers_match else
                        f"FAIL (comp={comp}, A={c}, B_gaps={bc})")
        else:
            results["点击Perform cut执行切割（偏移后）"] = "FAIL (no XMove handle)"

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
