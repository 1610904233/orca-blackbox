#!/usr/bin/env python3
# m8x_246_fix_model.py — 飞书基线 #246（模型右键菜单, P1）
# feishu: baseline#246
# 行文: 盘上有 1 个含孔洞/非流形边的模型 → 选中右键 → 修复模型 → 观察提示与切片
# 预期: 模型被修复（孔洞补齐）、可正常切片，或给出无法修复的明确提示
#
# 前置夹具 fixtures/broken_cube_hole.stl（probe_250_fixmodel 实证）：20mm
# 立方体缺顶面 = 10 三角形 / 4 条边界边；导入后信息面板明确报
# "Error: 4 non-manifold edges. (Repair)"、Volume 5333.33、Triangles 10。
# Fix Model 静默修复（无弹窗）：96 三角形 / 0 边界边 / 0 非流形边、
# Volume 7997.6；随后切片完成（slice_button_done）。
#
# 断言全部走存盘 3mf 的网格统计（三角形数/边界边/非流形边/有向体积）+
# 信息面板错误行 + 切片完成信号。
#
# 录像: artifacts/shots/m8x_246_fix_model/m8x_246_fix_model_run.mp4
import ctypes
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x246]"
BROKEN = HERE / "fixtures" / "broken_cube_hole.stl"

# object-menu scan around the plate-centre wireframe cube (probe: y=550 hits)
MENU_POINTS = ((1173, 536), (1173, 520), (1160, 530), (1185, 530),
               (1173, 550), (1150, 545), (1195, 545))


def mesh_stats(path):
    """[(tris, boundary_edges, nonmanifold_edges, abs_volume_mm3)] — one
    entry per <mesh> in every .model part. Volume via the divergence
    theorem (open meshes give the app's under-counted 5333 mm3)."""
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(path)
    out = []
    for name in z.namelist():
        if not name.endswith(".model"):
            continue
        try:
            root = ET.fromstring(z.read(name))
        except ET.ParseError:
            continue

        def ln(t):
            return t.rsplit("}", 1)[-1]

        for el in root.iter():
            if ln(el.tag) != "mesh":
                continue
            vs, tris = [], []
            for sub in el:
                if ln(sub.tag) == "vertices":
                    for v in sub:
                        vs.append((float(v.get("x")), float(v.get("y")),
                                   float(v.get("z"))))
                elif ln(sub.tag) == "triangles":
                    for t in sub:
                        tris.append((int(t.get("v1")), int(t.get("v2")),
                                     int(t.get("v3"))))
            edges = Counter()
            vol = 0.0
            for a, b, c in tris:
                for u, v in ((a, b), (b, c), (c, a)):
                    edges[tuple(sorted((u, v)))] += 1
                ax, ay, az = vs[a]
                bx, by, bz = vs[b]
                cx, cy, cz = vs[c]
                vol += (ax * (by * cz - bz * cy)
                        - ay * (bx * cz - bz * cx)
                        + az * (bx * cy - by * cx)) / 6.0
            out.append((len(tris),
                        sum(1 for k in edges.values() if k == 1),
                        sum(1 for k in edges.values() if k > 2),
                        round(abs(vol), 1)))
    return out


def repair_notice(session):
    """OCR the repair notification card (bottom-right): '... has been
    repaired: - broken_cube_hole.stl' (measured 18:23)."""
    import m7_common as m7
    from harness import mix_dialog_util as mdu
    img = m7.capture_bgr(session)
    crop = img[840:955, 1520:1915]
    words = mdu.ocr_words_img(crop, scale=3, psm=6)
    txt = " ".join(w[0] for w in words).lower()
    print(f"{LOG} repair notice: {txt[:110]!r}")
    return "repaired" in txt


def open_fix_menu(session):
    """Scan centre points for an object menu with Fix Model."""
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in MENU_POINTS:
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.5)
        winutil.real_right_click_screen(sx, sy)
        got = c152._poll_menu_at(session, sx, sy, timeout_s=2.5)
        if not got:
            continue
        rows = [l for _i, l in m7.list_menu(got[1])]
        if any("fix model" in (r or "").lower() for r in rows):
            print(f"{LOG} object menu @({cx},{cy}) rows={rows[:6]} ...")
            return got
        print(f"{LOG} @({cx},{cy}) non-object menu {rows[:4]}")
        m7.dismiss_menus(session)
    return None


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
    import m8x_241_auto_orient as c241
    from m3_common import add_common_args, boot_session, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        c158.import_model(session, BROKEN)
        time.sleep(3.0)
        info0 = m7.object_info_text(session)
        print(f"{LOG} info before: {info0[:120]!r}")

        p0 = Path(args.datadir).parent / "m8x_246_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        st0 = mesh_stats(p0)
        print(f"{LOG} P0 mesh={st0}")
        pre_broken = (len(st0) == 1 and st0[0][1] == 4 and st0[0][2] == 0)
        results["前置破面（4 条边界边 / 10 三角形）"] = (
            f"PASS ({st0[0]})" if pre_broken and st0[0][0] == 10
            else f"FAIL ({st0})")
        results["信息面板报告非流形错误"] = (
            f"PASS ({info0[60:110]!r})"
            if "non-manifold" in info0.lower() and "4" in info0
            else f"FAIL (info={info0[:100]!r})")
        if not pre_broken:
            return m7.m7_verdict(results)

        menu = open_fix_menu(session)
        results["对象右键菜单含 修复模型"] = "PASS" if menu else "FAIL"
        if not menu:
            return m7.m7_verdict(results)
        idx = m7.click_menu_row(session, menu[0], menu[1], "Fix Model")
        m7.dismiss_menus(session)
        results["点击 修复模型"] = (
            f"PASS (row={idx})" if idx is not None else "FAIL")
        if idx is None:
            return m7.m7_verdict(results)
        time.sleep(3.0)
        info1 = m7.object_info_text(session)
        print(f"{LOG} info after: {info1[:120]!r}")
        results["修复提示（has been repaired）"] = (
            "PASS" if repair_notice(session) else "FAIL (no notice card)")

        p1 = Path(args.datadir).parent / "m8x_246_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        st1 = mesh_stats(p1)
        print(f"{LOG} P1 mesh={st1}")
        closed = (len(st1) == 1 and st1[0][1] == 0 and st1[0][2] == 0)
        results["孔洞补齐（0 边界边 / 0 非流形边）"] = (
            f"PASS (tris={st1[0][0]})" if closed else f"FAIL ({st1})")
        vol_ok = len(st1) == 1 and st1[0][3] > 7500
        results["体积恢复（≈8000 mm³，原 5333）"] = (
            f"PASS (pre={st0[0][3]} -> post={st1[0][3]})" if vol_ok
            else f"FAIL (pre={st0[0][3]}, post={st1[0][3] if st1 else None})")
        results["信息面板错误行消失"] = (
            "PASS" if "non-manifold" not in info1.lower()
            else f"FAIL (info={info1[:100]!r})")

        sliced = slice_and_wait(session, model_arrived=True, timeout_s=90)
        results["修复后可正常切片"] = "PASS" if sliced else "FAIL"
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
