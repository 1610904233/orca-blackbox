#!/usr/bin/env python3
# m8x_302_cut_dovetail_preview_consistency.py — 飞书基线 #302（冒烟, P0）
# feishu: baseline#302
# 行文: 导入标准立方体，调整大小 150×150×150，切割平面在正中；
#       Cut 面板切换 Dovetail（燕尾榫），Count=3，Gap=8mm；
#       切割前记录预览（榫个数、相邻间距、形状、整组位置）→ 点击
#       「Perform cut」→ 旋转视角分别查看 A/B 两件切面 → 与预览逐项对比。
# 预期（用户 12-23 更新）:
#       1、A、B 切面上榫槽的个数、间距、形状、位置与切割前预览完全一致。
#       2、A 上的榫头和 B 上的榫槽正好互补：B 翻转对到 A 上轮廓完全重合。
#       3、3 个榫大小一致、间距均匀。
#
# 实测口径（12-23，最新包 orca250_1220_94d7c44）：
#   - Cut 图标需 Developer mode（Preferences 滚动到底部勾选）；工具栏
#     左移后 Cut 在 (1218,84)；面板 Mode 下拉 (1383,136) -> Dovetail
#     (1390,192)；
#   - 150³ Cube 上默认 Dovetail 参数 Depth 11.37 / Width 45.47 在 Count=3
#     时放不下（Warning: Cut plane with groove is invalid，Perform 置灰）。
#     按用户录屏手动参数口径调整：Depth=6.00、Width≈24.80、Count=3、
#     Gap=8.00；此时无 Warning、Perform cut 可点；面板 Spacing=39.73
#     （= Width 24.80 + 2*Depth/tan60 6.93 + Gap 8.00）；
#   - 数值输入通道：Cut 的 BBLDragFloat 框需双击进入编辑（出现全选高亮），
#     并立即向 wxGLCanvas 发送 WM_CHAR 才落盘；中间截图/延迟会丢焦点。
#     Width 用左侧滑条点击 x=1347 精确落到 24.80，Depth/Gap 单字符输入；
#   - 执行切割后 Objects 树 = Cube_A / Cube_B；导出 3mf 中两对象网格
#     体积和≈150.001³；沿切面两侧做截面采样（y=0）：
#       * 切面处 A 有 3 个等宽榫带（中心约 -39.73/0/+39.73，间距≈39.73），
#         B 为互补的 2 个榫槽 + 两侧基体，每个采样点 A/B 恰有一个实体；
#       * 界面附近 (zoff=+2.5) 榫带宽≈24.8=面板 Width；深端
#         (zoff=-2.5) 宽≈30.5（60°燕尾外扩），间距-深端宽≈Gap 8；
#         两侧偏移 +4/-4 处分别为完整 A/B 实体（半块）；
#   - 录屏展示：面板参数与完整预览（3 榫）→ Perform cut → Objects 面板
#     分别隐藏 A/B 并用 View>Top / View>Bottom 查看两件切面（3 榫形状
#     一致、互补）。
#
# 录像: artifacts/shots/m8x_302_cut_dovetail_preview_consistency/m8x_302_cut_dovetail_preview_consistency_run.mp4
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

LOG = "[m8x302]"
NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
# screen geometry after maximize (1920x1080, en_US, Developer mode on)
CUT_SLOT = (1218, 84)
MODE_COMBO = (1383, 136)
DOVETAIL_ROW = (1390, 192)
PLUS_BTN = (1454, 423)
DEPTH_BOX = (1402, 266)
WIDTH_TRACK = (1347, 293)
GAP_BOX = (1430, 453)
DOVETAIL_ANGLES = dict(flap=60.0)
WM_CHAR = 0x0102


def screen_bgr():
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    return cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                        cv2.COLOR_BGRA2BGR)


def panel_words(session):
    from harness import mix_dialog_util as mdu
    img = screen_bgr()
    ws = mdu.ocr_words_img(img[100:760, 1150:1700], scale=2, psm=6)
    return [(w[0], w[1] + 1150, w[2] + 100, w[3], w[4]) for w in ws]


def ocr_box(box, scale=4, psm=7):
    from harness import mix_dialog_util as mdu
    x0, y0, x1, y1 = box
    img = screen_bgr()
    ws = mdu.ocr_words_img(img[y0:y1, x0:x1], scale=scale, psm=psm)
    return [w[0] for w in ws]


def parse_num(tokens):
    """Parse a %.2f display; tesseract sometimes drops the dot ('2480')."""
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


def read_depth(session):
    return parse_num(ocr_box((1366, 250, 1442, 283)))


def read_width(session):
    return parse_num(ocr_box((1366, 280, 1442, 312)))


def read_gap(session):
    return parse_num(ocr_box((1404, 438, 1478, 470)))


def read_spacing(session):
    return parse_num(ocr_box((1270, 468, 1400, 502)))


def read_count(session):
    ws = panel_words(session)
    toks = [w[0] for w in ws]
    for i, t in enumerate(toks):
        if t.lower().startswith("count"):
            for nxt in toks[i + 1:i + 4]:
                m = re.search(r"\d+", nxt)
                if m:
                    return int(float(m.group(0)))
    for t in ocr_box((1320, 410, 1406, 434)):
        m = re.search(r"\d+", t)
        if m:
            v = int(float(m.group(0)))
            if 1 <= v <= 20:
                return v
    return None


def hold_click(x, y, hold=120, wait=0.8):
    from harness import winutil
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y, hold_ms=hold)
    time.sleep(wait)


def setup_cut_dovetail(session):
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil
    dlg = c296.open_prefs(session)
    if dlg:
        c296.toggle_devmode(session, dlg)
    time.sleep(1.0)
    ok_cube = c273.add_cube(session)
    time.sleep(1.5)
    pt = m7.select_object_strict(session)
    ok_scale, scale_txt = m7.op_gizmo_field(
        session, lambda t: "scale" in t, "scale", 0, "555.56")
    time.sleep(1.0)
    info = m7.object_info_text(session)
    print(f"{LOG} setup cube={ok_cube} select={pt} scale={ok_scale}/"
          f"{scale_txt} info={info[:120]!r}")
    winutil.user32.SetCursorPos(*CUT_SLOT)
    time.sleep(0.2)
    winutil.real_click_screen(*CUT_SLOT, hold_ms=120)
    time.sleep(2.0)
    winutil.user32.SetCursorPos(*MODE_COMBO)
    time.sleep(0.2)
    winutil.real_click_screen(*MODE_COMBO, hold_ms=150)
    time.sleep(0.8)
    winutil.user32.SetCursorPos(*DOVETAIL_ROW)
    time.sleep(0.2)
    winutil.real_click_screen(*DOVETAIL_ROW, hold_ms=150)
    time.sleep(1.5)
    for _ in range(2):
        hold_click(*PLUS_BTN, hold=130, wait=0.9)
    toks = [w[0] for w in panel_words(session)]
    ok = ("Dovetail" in toks and read_count(session) == 3)
    print(f"{LOG} cut_dovetail ok={ok} count={read_count(session)} "
          f"tokens={toks[:30]}")
    return ok_cube and ok_scale and ok, info


def type_single_char(session, x, y, ch, reader, target, tol=0.03,
                     tries=4, tag=""):
    from harness import winutil
    canvas = winutil.deepest_child_at(session.hwnd, x, y)
    val = None
    for i in range(tries):
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.25)
        winutil.user32.SetCursorPos(x, y)
        time.sleep(0.2)
        winutil.real_click_screen(x, y, hold_ms=70)
        time.sleep(0.08)
        winutil.real_click_screen(x, y, hold_ms=70)
        winutil._send_msg(canvas, WM_CHAR, ord(ch), 0)
        time.sleep(0.5)
        val = reader(session)
        print(f"{LOG} {tag} attempt{i} typed='{ch}' read={val}")
        if val is not None and abs(val - target) <= tol:
            return True, val
    return False, val


def set_width_slider(session):
    val = None
    for attempt, x in enumerate((WIDTH_TRACK[0], 1346, 1348,
                                 WIDTH_TRACK[0])):
        hold_click(x, WIDTH_TRACK[1], hold=120, wait=1.0)
        val = read_width(session)
        print(f"{LOG} width slider x={x} attempt={attempt} read={val}")
        if val is not None and 23.5 <= val <= 26.0:
            return True, val
    return False, val


def perform_cut(session, out_dir):
    import m7_common as m7
    ws = panel_words(session)
    toks = [w[0].lower() for w in ws]
    warn = [t for t in toks if "warning" in t or "invalid" in t]
    perf = next((w for w in ws if w[0].lower().startswith("perform")), None)
    print(f"{LOG} preview perform={perf} warn={warn} "
          f"panel_has_cut={'cut' in toks}")
    if not perf or warn:
        return False, ws
    px, py = int(perf[1] + 35), int(perf[2] + 5)
    hold_click(px, py, hold=150, wait=5.0)
    info = m7.object_info_text(session)
    print(f"{LOG} after cut info={info[:160]!r}")
    return True, ws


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


def x_runs(V, T, z, y=0.0, xlim=(-75.001, 75.001), n=601):
    """Occupancy intervals of solid on line (x, y, z) by +Y ray casting."""
    tris = []
    for ia, ib, ic in T:
        az = V[ia][2]
        bz = V[ib][2]
        cz = V[ic][2]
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


def analyze_cut_3mf(path):
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        na = next(n for n in names if n.endswith(".model")
                  and "cube_a" in n.lower())
        nb = next(n for n in names if n.endswith(".model")
                  and "cube_b" in n.lower())
        VA, TA = parse_model(na, zf)
        VB, TB = parse_model(nb, zf)
    vol_a = abs(mesh_volume(VA, TA))
    vol_b = abs(mesh_volume(VB, TB))
    w = max(v[0] for v in VA) - min(v[0] for v in VA)
    half = w / 2.0  # cube 150 -> half height to cut plane
    plane_a = max(v[2] for v in VA) - half
    plane_b = min(v[2] for v in VB) + half
    zs = {}
    for zoff in (-4.0, -2.8, -2.0, 0.0, 2.0, 2.8, 4.0):
        ra, ma = x_runs(VA, TA, plane_a + zoff)
        rb, mb = x_runs(VB, TB, plane_b + zoff)
        both = sum(1 for a, b in zip(ma, mb) if a and b)
        neither = sum(1 for a, b in zip(ma, mb) if not a and not b)
        zs[zoff] = {
            "a": ra, "b": rb, "both": both,
            "neither": neither, "n": len(ma),
        }
    return {
        "names": (na, nb), "vol_a": vol_a, "vol_b": vol_b,
        "half": half, "plane_a": plane_a, "plane_b": plane_b,
        "zs": zs,
    }


def find_printable_rows(session):
    """Find the two green Printable checkbox rows under Plate 1 (x≈301..314)."""
    img = screen_bgr()
    ys = []
    for y in range(560, 690):
        cnt = 0
        for x in range(298, 318):
            r, g, b = img[y, x]
            if g > 100 and r < 160 and b < 200 and (g > r + 30 or g > b + 30):
                cnt += 1
        if cnt >= 6:
            ys.append(y)
    groups = []
    for y in ys:
        if groups and y - groups[-1][-1] <= 2:
            groups[-1].append(y)
        else:
            groups.append([y])
    out = [int(sum(g) / len(g)) for g in groups if len(g) >= 8]
    print(f"{LOG} printable rows y={out}")
    return out


def toggle_printable_row(session, y_row, tag):
    """Click the green Printable check icon (x=308) on an Objects-tree row."""
    from harness import winutil
    def is_green():
        img = screen_bgr()
        r, g, b = img[y_row, 308]
        return g > 100 and r < 160 and (g > r + 25 or g > b + 25)
    before = is_green()
    winutil.user32.SetCursorPos(308, y_row)
    time.sleep(0.25)
    winutil.real_click_screen(308, y_row, hold_ms=100)
    time.sleep(1.2)
    after = is_green()
    print(f"{LOG} toggle Printable {tag} y={y_row} green {before}->{after}")
    return before != after


def focus_viewport(session):
    from harness import winutil
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.2)
    winutil.user32.SetCursorPos(700, 700)
    time.sleep(0.2)
    winutil.real_click_screen(700, 700, hold_ms=100)
    time.sleep(0.5)


def ctrl_view(session, vk):
    """Ctrl + 1/2/3/4/5/6 = Top/Bottom/Front/Rear/Left/Right (GLCanvas3D)."""
    from harness import winutil
    focus_viewport(session)
    winutil.user32.keybd_event(0x11, 0, 0, 0)
    time.sleep(0.06)
    winutil.user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.06)
    winutil.user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.06)
    winutil.user32.keybd_event(0x11, 0, 2, 0)
    time.sleep(1.4)


def orbit_drag(session, dx, dy=0, steps=18):
    """Right-drag orbit in the viewport."""
    from harness import winutil
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.2)
    x0, y0 = 750, 500
    x1, y1 = x0 + dx, y0 + dy
    winutil.user32.SetCursorPos(x0, y0)
    time.sleep(0.2)
    winutil.user32.mouse_event(0x0008, 0, 0, 0, 0)
    time.sleep(0.1)
    for i in range(1, steps + 1):
        winutil.user32.SetCursorPos(x0 + (x1 - x0) * i // steps,
                                    y0 + (y1 - y0) * i // steps)
        time.sleep(0.05)
    time.sleep(0.1)
    winutil.user32.mouse_event(0x0010, 0, 0, 0, 0)
    time.sleep(1.2)


def img_diff(a, b):
    import numpy as np
    return float(np.abs(a.astype(int) - b.astype(int)).mean())


def main() -> int:
    import argparse
    import cv2
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_286_flush_destination_combo as c286
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    out_dir = Path(args.datadir).parent
    p3 = out_dir / "m8x_302_cut_dovetail.3mf"
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_setup, info0 = setup_cut_dovetail(session)
        results["Cube150³ + Cut Dovetail 面板打开"] = (
            f"PASS (info={info0[:80]!r})" if ok_setup else
            f"FAIL (setup={ok_setup}, info={info0[:100]!r})")
        if not ok_setup:
            return m7.m7_verdict(results)

        ok_d, v_d = type_single_char(session, *DEPTH_BOX, "6",
                                     read_depth, 6.0, tag="Depth")
        ok_w, v_w = set_width_slider(session)
        exp_lower0 = ((v_w or 0.0)
                      + 2.0 * (v_d or 0.0) / math.tan(
                          math.radians(DOVETAIL_ANGLES["flap"])))

        def gap_reader(s):
            sp = read_spacing(s)
            if sp is not None:
                return round(sp - exp_lower0, 2)
            return read_gap(s)

        ok_g, v_g = type_single_char(session, *GAP_BOX, "8",
                                     gap_reader, 8.0, tag="Gap")
        cnt = read_count(session)
        spc = read_spacing(session)
        print(f"{LOG} values depth={v_d} width={v_w} gap={v_g} "
              f"gap_direct={read_gap(session)} count={cnt} spacing={spc}")

        # 切割前预览：缩小视图左移，完整显示 3 个燕尾榫与面板
        from harness import winutil
        winutil.user32.SetCursorPos(800, 550)
        time.sleep(0.2)
        winutil.real_wheel_screen(800, 550, -2)
        time.sleep(1.0)
        img = screen_bgr()
        cv2.imwrite(str(out_dir / "m8x_302_preview.png"), img)
        ws = panel_words(session)
        toks_l = [w[0].lower() for w in ws]
        warn = [t for t in toks_l if "warning" in t or "invalid" in t]
        perf = any("perform" in t for t in toks_l)
        exp_lower = ((v_w or 0.0)
                     + 2.0 * (v_d or 0.0) / math.tan(
                         math.radians(DOVETAIL_ANGLES["flap"])))
        exp_sp = exp_lower + (v_g or 0.0)
        preview_ok = bool(
            ok_d and ok_w and ok_g and cnt == 3
            and v_d is not None and abs(v_d - 6.0) <= 0.05
            and v_w is not None and 23.5 <= v_w <= 26.0
            and v_g is not None and abs(v_g - 8.0) <= 0.05
            and spc is not None and abs(spc - exp_sp) <= 0.15
            and not warn and perf)
        results["前置条件与切割前预览（Count3/Gap8，无无效告警）"] = (
            f"PASS (Depth={v_d:.2f} Width={v_w:.2f} Count={cnt} "
            f"Gap={v_g:.2f} Spacing={spc:.2f}≈{exp_sp:.2f}, "
            f"Perform可点, no Warning)"
            if preview_ok else
            f"FAIL (depth={ok_d}/{v_d}, width={ok_w}/{v_w}, "
            f"gap={ok_g}/{v_g}, count={cnt}, spacing={spc}/{exp_sp}, "
            f"warn={warn}, perform={perf}, toks={[w[0] for w in ws][:40]})")
        if not preview_ok:
            return m7.m7_verdict(results)

        cut_ok, _ws = perform_cut(session, out_dir)
        time.sleep(1.0)
        cv2.imwrite(str(out_dir / "m8x_302_after_cut.png"), screen_bgr())
        save_ok = c241.save_project(session, p3)
        time.sleep(1.0)
        size = p3.stat().st_size if p3.exists() else 0
        print(f"{LOG} cut_ok={cut_ok} save3mf={save_ok} size={size}")
        results["点击Perform cut执行切割"] = (
            f"PASS (3mf={size} bytes)" if cut_ok and size > 10000 else
            f"FAIL (cut_ok={cut_ok}, save={save_ok}, size={size})")
        if not (cut_ok and size > 10000):
            return m7.m7_verdict(results)

        info = analyze_cut_3mf(p3)
        z0 = info["zs"][0.0]
        ra = z0["a"]
        rb = z0["b"]
        centers = [(a + b) / 2.0 for a, b in ra]
        widths = [b - a for a, b in ra]
        gaps = [centers[i + 1] - centers[i] for i in range(len(centers) - 1)]
        exp_vol = 150.0 ** 3
        sum_vol = info["vol_a"] + info["vol_b"]
        vols_ok = abs(sum_vol - exp_vol) / exp_vol < 0.01
        names_ok = ("Cube_A" in info["names"][0]
                    and "Cube_B" in info["names"][1])
        results["执行切割后生成A/B两件且网格完整"] = (
            f"PASS (Cube_A={info['vol_a']:.0f}mm³, "
            f"Cube_B={info['vol_b']:.0f}mm³, sum={sum_vol:.0f}≈"
            f"150³={exp_vol:.0f}, files={info['names']})"
            if cut_ok and names_ok and vols_ok else
            f"FAIL (names={info['names']}, vols={info['vol_a']:.1f}/"
            f"{info['vol_b']:.1f} sum={sum_vol:.1f})")

        # 3 个等大榫 + 间距/位置与预览参数一致
        exp_lower = v_w + 2.0 * v_d / math.tan(
            math.radians(DOVETAIL_ANGLES["flap"]))
        exp_sp = exp_lower + v_g
        lower_runs = info["zs"][-2.8]["a"]
        upper_runs = info["zs"][2.8]["a"]
        lower_w = [b - a for a, b in lower_runs]
        upper_w = [b - a for a, b in upper_runs]
        exp_center_gap = (spc if spc is not None else exp_sp)
        geom_ok = bool(
            len(ra) == 3 and len(rb) == 4
            and all(abs(w - widths[0]) <= 0.5 for w in widths)
            and all(abs(g - gaps[0]) <= 0.5 for g in gaps)
            and all(abs(g - exp_center_gap) <= 0.6 for g in gaps)
            and abs(centers[1]) <= 0.6
            and abs(centers[0] + centers[2]) <= 0.6
            and len(lower_w) == 3 and len(upper_w) == 3
            and abs(sum(lower_w) / 3.0 - exp_lower) <= 1.0
            and abs(sum(upper_w) / 3.0 - v_w) <= 0.8
            and (sum(lower_w) / 3.0 - sum(upper_w) / 3.0) >= 4.0)
        results["切面3榫个数/大小/间距/形状与预览参数一致"] = (
            f"PASS (zoff0: A3带@{[round(c,2) for c in centers]} "
            f"spacing={[round(g,2) for g in gaps]} widths="
            f"{[round(w,2) for w in widths]}; 上端宽="
            f"{sum(upper_w)/3:.2f}≈Width{v_w:.2f}, 深端宽="
            f"{sum(lower_w)/3:.2f}≈{exp_lower:.2f}, 外扩60°)"
            if geom_ok else
            f"FAIL (ra={[(round(a,2),round(b,2)) for a,b in ra]}, "
            f"rb={[(round(a,2),round(b,2)) for a,b in rb]}, "
            f"centers={centers}, widths={widths}, gaps={gaps}, "
            f"upper={upper_w}, lower={lower_w}, exp={exp_lower}, "
            f"panel_sp={spc})")

        # A/B 互补 + 切面轮廓位置重合
        comp_ok = True
        comp_details = []
        for zoff in (-2.0, 0.0, 2.0):
            d = info["zs"][zoff]
            both_frac = d["both"] / d["n"]
            neither_frac = d["neither"] / d["n"]
            comp_details.append((zoff, round(both_frac, 3),
                                 round(neither_frac, 3)))
            if both_frac > 0.02 or neither_frac > 0.02:
                comp_ok = False
        full_ok = bool(
            info["zs"][4.0]["a"] and len(info["zs"][4.0]["a"]) == 1
            and info["zs"][4.0]["b"] and len(info["zs"][4.0]["b"]) == 1
            and info["zs"][-4.0]["a"] and len(info["zs"][-4.0]["a"]) == 1
            and info["zs"][-4.0]["b"] and len(info["zs"][-4.0]["b"]) == 1)
        results["A榫头与B榫槽互补（轮廓重合，无重叠/空隙）"] = (
            f"PASS (A/B采样重叠/空隙: {comp_details}; "
            f"zoff+4仅A/仅B与-4互补半块)"
            if comp_ok else
            f"FAIL (details={comp_details}, "
            f"z+4={info['zs'][4.0]}, z-4={info['zs'][-4.0]})")

        # 录屏展示：Objects 面板分别隐藏 A/B，旋转/切换视角查看切面
        try:
            c286.click_scope(session, "Objects")
            time.sleep(1.5)
            rows = find_printable_rows(session)
            img_tree = screen_bgr()
            cv2.imwrite(str(out_dir / "m8x_302_objects_tree.png"), img_tree)
            if len(rows) >= 2:
                y_a, y_b = rows[0], rows[1]  # tree order: Cube_A, Cube_B
                print(f"{LOG} tree rows Cube_A y={y_a} Cube_B y={y_b}")
                # Cube_B cut face: exclude Cube_A (Printable off) + Top view
                toggle_printable_row(session, y_a, "Cube_A(off)")
                ctrl_view(session, 0x31)  # Ctrl+1 Top
                img_b = screen_bgr()
                cv2.imwrite(str(out_dir / "m8x_302_B_cutface_top.png"), img_b)
                orbit_drag(session, 120, 0)
                img_b2 = screen_bgr()
                cv2.imwrite(str(out_dir / "m8x_302_B_cutface_orbit.png"),
                            img_b2)
                # Cube_A cut face: re-enable A, exclude B, Top + orbit
                toggle_printable_row(session, y_a, "Cube_A(on)")
                toggle_printable_row(session, y_b, "Cube_B(off)")
                ctrl_view(session, 0x31)
                img_a = screen_bgr()
                cv2.imwrite(str(out_dir / "m8x_302_A_cutface_top.png"), img_a)
                orbit_drag(session, -120, 0)
                img_a2 = screen_bgr()
                cv2.imwrite(str(out_dir / "m8x_302_A_cutface_orbit.png"),
                            img_a2)
                toggle_printable_row(session, y_b, "Cube_B(on)")
                ctrl_view(session, 0x31)
                cv2.imwrite(str(out_dir / "m8x_302_AB_restored_top.png"),
                            screen_bgr())
                dab = img_diff(img_a, img_b)
                dorb = img_diff(img_b2, img_b)
                results["旋转视角查看A/B切面（隐藏另一件）"] = (
                    f"PASS (tree rows A={y_a} B={y_b}, "
                    f"Cut face view diff A/B={dab:.1f}, orbit diff={dorb:.1f}; "
                    f"Top view + right-drag orbit for both parts)"
                    if dab > 1.0 and dorb > 0.5 else
                    f"FAIL (tree rows A={y_a} B={y_b}, A/B diff={dab:.2f}, "
                    f"orbit diff={dorb:.2f})")
            else:
                results["旋转视角查看A/B切面（隐藏另一件）"] = (
                    f"FAIL (rows={rows}, img={img_tree.shape})")
        except Exception as e:
            print(f"{LOG} view inspection exc={e}")
            results["旋转视角查看A/B切面（隐藏另一件）"] = f"FAIL ({e})"

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
