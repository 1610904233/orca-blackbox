#!/usr/bin/env python3
# m8x_247_split.py — 飞书基线 #247（模型右键菜单, P1）
# feishu: baseline#247
# 行文: 盘上有 1 个含多个不相连壳体的模型 → 选中右键 → 拆分 → 观察对象列表/盘面
# 预期: 不相连壳体被拆分为独立对象/部件，可分别选中/着色
#
# 前置夹具 fixtures/two_shells.stl（probe_250_split 实证）：两个 16mm 立方体
# 相距 50mm 写在同一 STL → 导入为 1 个对象（24 三角形 / 2 壳体）。
# 右键 Split → 子菜单 [To Objects, To Parts] → To Objects：
#   Objects 树 1→2 行；存盘 2 个网格（各 12 三角形 / 1 壳体）；盘上 2 个对象；
#   两个立方体可分别点选（信息面板）。
#
# 录像: artifacts/shots/m8x_247_split/m8x_247_split_run.mp4
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x247]"
FIX = HERE / "fixtures" / "two_shells.stl"
# two cubes at plate-centre +/-25mm (~40px at this zoom); 1130 was probe-proven
CUBE_PTS = ((1130, 536), (1215, 536))


def mesh_stats(path):
    """[(tris, shells)] per <mesh> (vertices welded by rounded coords)."""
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
            coords, tris = [], []
            for sub in el:
                if ln(sub.tag) == "vertices":
                    for v in sub:
                        coords.append((round(float(v.get("x")), 3),
                                       round(float(v.get("y")), 3),
                                       round(float(v.get("z")), 3)))
                elif ln(sub.tag) == "triangles":
                    for t in sub:
                        tris.append((int(t.get("v1")), int(t.get("v2")),
                                     int(t.get("v3"))))
            uniq = {}
            ids = [uniq.setdefault(c, len(uniq)) for c in coords]
            par = list(range(len(uniq)))

            def f(x):
                while par[x] != x:
                    par[x] = par[par[x]]
                    x = par[x]
                return x

            for a, b, c in tris:
                a, b, c = ids[a], ids[b], ids[c]
                par[f(a)] = f(b)
                par[f(b)] = f(c)
            out.append((len(tris), len({f(i) for i in range(len(uniq))})))
    return out


def open_split_menu(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in ((1130, 536), (1215, 536), (1173, 536), (1130, 520),
                   (1215, 520), (1140, 550), (1205, 550)):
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
        if any("split" in (r or "").lower() for r in rows):
            print(f"{LOG} object menu @({cx},{cy}) rows={rows[:8]} ...")
            return got
        print(f"{LOG} @({cx},{cy}) non-object menu {rows[:4]}")
        m7.dismiss_menus(session)
    return None


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
    import m8x_188 as c188
    import m8x_241_auto_orient as c241
    from harness import winutil
    from m3_common import add_common_args, boot_session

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

        c158.import_model(session, FIX)
        time.sleep(3.0)
        info0 = m7.object_info_text(session)
        print(f"{LOG} info: {info0[:100]!r}")
        rows0 = c241.object_rows(session)
        p0 = Path(args.datadir).parent / "m8x_247_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        st0 = mesh_stats(p0)
        print(f"{LOG} P0 mesh={st0}")
        pre_ok = (rows0 == 1 and len(st0) == 1
                  and st0[0] == (24, 2))
        results["前置 1 个对象 / 2 个壳体"] = (
            f"PASS (rows={rows0}, mesh={st0[0]})" if pre_ok
            else f"FAIL (rows={rows0}, mesh={st0})")
        if not pre_ok:
            return m7.m7_verdict(results)

        menu = open_split_menu(session)
        results["对象右键菜单含 拆分"] = "PASS" if menu else "FAIL"
        if not menu:
            return m7.m7_verdict(results)
        sub = m7.click_menu_row(session, menu[0], menu[1], "Split",
                                nested=True)
        sub_rows = []
        if sub:
            _idx, (shwnd, shmenu) = sub
            sub_rows = [l for _i, l in m7.list_menu(shmenu)]
            print(f"{LOG} split submenu rows={sub_rows}")
        results["拆分二级子菜单（To Objects / To Parts）"] = (
            f"PASS ({sub_rows})"
            if any("object" in (r or "").lower() for r in sub_rows)
            else f"FAIL (rows={sub_rows})")
        choice = next((r for r in sub_rows
                       if "object" in (r or "").lower()), None)
        clicked = (m7.click_menu_row(session, shwnd, shmenu, choice)
                   is not None) if choice else False
        m7.dismiss_menus(session)
        results["点击 拆分为对象（To Objects）"] = (
            "PASS" if clicked else "FAIL")
        if not clicked:
            return m7.m7_verdict(results)
        time.sleep(2.5)

        rows1 = c241.object_rows(session)
        results["拆分后 2 个独立对象（树 rows=2）"] = (
            f"PASS (rows={rows1})" if rows1 == 2 else f"FAIL (rows={rows1})")
        p1 = Path(args.datadir).parent / "m8x_247_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        st1 = mesh_stats(p1)
        items1, plates1 = c188.project_geom(p1)
        print(f"{LOG} P1 mesh={st1} plates={plates1}")
        split_ok = (len(st1) == 2
                    and all(t == (12, 1) for t in st1)
                    and len(items1) == 2)
        results["壳体拆为 2 个单壳对象（各 12 三角形）"] = (
            f"PASS (mesh={st1})" if split_ok else f"FAIL (mesh={st1})")
        results["两个对象都在盘上"] = (
            f"PASS (plates={ {k: len(v) for k, v in plates1.items()} })"
            if sum(len(v) for v in plates1.values()) == 2 else "FAIL")

        sels = []
        for cx, cy in CUBE_PTS:
            sx, sy = m7.client(session, cx, cy)
            winutil.force_set_foreground(session.hwnd)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.2)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.8)
            ok = m7.object_selected(session)
            sels.append((cx, cy, ok, m7.object_info_text(session)[:40]))
        print(f"{LOG} selections={sels}")
        results["两个对象可分别选中"] = (
            f"PASS ({[(x, y) for x, y, ok, _ in sels if ok]})"
            if all(ok for _x, _y, ok, _ in sels)
            else f"FAIL (sels={[(x, y, ok) for x, y, ok, _ in sels]})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
