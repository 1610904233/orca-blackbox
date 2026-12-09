#!/usr/bin/env python3
# m8x_249_add_part.py — 飞书基线 #249（模型右键菜单, P1）
# feishu: baseline#249
# 行文: 盘上有对象 A → 选中 A 右键 → 添加部件 → 二级页面选 part.stl
# 预期: 弹出二级页面，part.stl 被加入为 A 的部件，选中模型 A 会将 part.stl
#       一并选中
#
# 前置夹具 fixtures/part.stl（10mm 立方体）。probe_250_addpart 实证：
# Add Part 子菜单 = [Load..., Cube, Cylinder, Sphere, Cone, Disc, Torus,
# Text, SVG]；Load... 选 part.stl 后：
#   存盘 1 个 build item / 2 个部件网格（parts=[2]）；
#   model_settings.config 含部件名 part.stl；
#   Objects 树 = Cube(父) + Cube/part.stl(部件行)；
#   点部件行信息面板显示 "Part name: part.stl"；点父行显示 "Object name: Cube"。
#
# 录像: artifacts/shots/m8x_249_add_part/m8x_249_add_part_run.mp4
import re
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x249]"
PART = HERE / "fixtures" / "part.stl"


def project_facts(path):
    """(meshes_per_build_item, model_settings part names)."""
    import xml.etree.ElementTree as ET
    z = zipfile.ZipFile(path)
    root_name = "3D/3dmodel.model"
    roots = {root_name: ET.fromstring(z.read(root_name))}
    for name in z.namelist():
        if name.endswith(".model") and name != root_name:
            try:
                roots[name] = ET.fromstring(z.read(name))
            except ET.ParseError:
                pass

    def ln(t):
        return t.rsplit("}", 1)[-1]

    def attr(el, local):
        for k, v in el.attrib.items():
            if k.rsplit("}", 1)[-1] == local:
                return v
        return None

    objs = {}
    for fname, rt in roots.items():
        for el in rt.iter():
            if ln(el.tag) == "object":
                objs[(fname, el.get("id"))] = el

    def count(fname, oid, depth=0):
        el = objs.get((fname, oid))
        if el is None or depth > 8:
            return 0
        n = 0
        for ch in el:
            if ln(ch.tag) == "mesh":
                n += 1
            elif ln(ch.tag) == "components":
                for c in ch:
                    if ln(c.tag) != "component":
                        continue
                    p = attr(c, "path")
                    n += count(p.lstrip("/") if p else fname,
                               c.get("objectid"), depth + 1)
        return n

    items = [it for it in roots[root_name].iter() if ln(it.tag) == "item"]
    structure = [count(root_name, it.get("objectid")) for it in items]
    names = []
    if "Metadata/model_settings.config" in z.namelist():
        cfg = z.read("Metadata/model_settings.config").decode("utf-8",
                                                               "replace")
        names = re.findall(r'key="name" value="([^"]+)"', cfg)
    return structure, names


def tree_rows(session):
    """[(text, (cx, cy))] of the Objects tree rows (psm 3+11 union).

    Switches to the Objects page when needed and expands the Plate node,
    mirroring m8x_241.object_rows (the panel is still on Process after an
    import)."""
    import m8x_152 as c152
    from harness import export_util, mix_dialog_util as mdu, winutil
    from harness.anchors import capture_bgr

    rows = export_util._children_texts(session.hwnd)
    proc = next(((t, r) for t, r, h in rows if t.strip() == "Process"), None)
    adv = next(((t, r) for t, r, h in rows if t.strip() == "Advanced"), None)
    if not (proc and adv):
        return []
    y0, y1 = proc[1][1] - 8, proc[1][3] + 8

    def ocr():
        img = capture_bgr(session)
        crop = img[y1 + 2:800, 0:430]
        out = []
        for psm in (3, 11):
            out += [(w[0], w[1], w[2] + y1 + 2, w[3], w[4])
                    for w in mdu.ocr_words_img(crop, scale=3, psm=psm)]
        return out

    def clusters(words):
        outside = next((w for w in words if "outside" in w[0].lower()),
                       None)
        if not outside:
            return []
        plate = next((w for w in words
                      if w[2] < outside[2]
                      and (w[0].lower() == "plate"
                           or w[0].lower().startswith("plate "))), None)
        search = next((w for w in words if w[0].lower() == "search"), None)
        hi = outside[2] - 6
        lo = (plate[2] + 13) if plate else \
            ((search[2] + 16) if search else hi - 120)
        cand = [w for w in words if lo <= w[2] <= hi and w[1] > 20]
        groups = []
        for w in sorted(cand, key=lambda w: w[2]):
            if not groups or w[2] - groups[-1][-1][2] > 10:
                groups.append([w])
            else:
                groups[-1].append(w)
        out = []
        for cl in groups:
            named = [w for w in cl
                     if any(ch.isalpha() for ch in w[0]) and len(w[0]) >= 2]
            if not named:
                continue
            text = " ".join(w[0] for w in cl)
            out.append((text, (60, sum(w[2] for w in cl) // len(cl) + 5)))
        return out

    words = ocr()
    if not any(w[0].lower() == "plate" or "outside" in w[0].lower()
               for w in words):
        band = c152._ocr_band(session, y0, y1, scale=3)
        objw = next((w for w in band if "bject" in w[0].lower()), None)
        cx = objw[1] + objw[3] // 2 if objw else \
            (proc[1][2] + adv[1][0]) // 2
        cy = objw[2] + objw[4] // 2 if objw else (y0 + y1) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.3)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.2)
        words = ocr()

    out = clusters(words)
    if not out:
        outside = next((w for w in words if "outside" in w[0].lower()),
                       None)
        plate = next((w for w in words
                      if outside and w[2] < outside[2]
                      and (w[0].lower() == "plate"
                           or w[0].lower().startswith("plate "))), None)
        if plate:
            px = plate[1] + plate[3] // 2
            py = plate[2] + plate[4] // 2
            print(f"{LOG} tree: expand Plate @({px},{py})")
            winutil.user32.SetCursorPos(px, py)
            time.sleep(0.3)
            winutil.real_click_screen(px, py)
            time.sleep(1.2)
            out = clusters(ocr())
    return out


def main() -> int:
    import argparse
    import ctypes

    import m7_common as m7
    import m8x_152 as c152
    import m8x_241_auto_orient as c241
    from harness import export_util, import_util, winutil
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

        m7.op_add_primitive(session, "cube")
        time.sleep(1.5)
        p0 = Path(args.datadir).parent / "m8x_249_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        st0, names0 = project_facts(p0)
        results["P0 基线（1 个对象 1 个部件）"] = (
            f"PASS (parts={st0})" if st0 == [1] else f"FAIL (parts={st0})")
        if st0 != [1]:
            return m7.m7_verdict(results)

        got = None
        for cx, cy in ((1173, 536), (1172, 521), (1173, 550), (1160, 530),
                       (1185, 530)):
            sx, sy = m7.client(session, cx, cy)
            winutil.force_set_foreground(session.hwnd)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.5)
            winutil.real_right_click_screen(sx, sy)
            cand = c152._poll_menu_at(session, sx, sy, timeout_s=2.5)
            if not cand:
                continue
            labels = [l for _i, l in m7.list_menu(cand[1])]
            if any("add part" in (r or "").lower() for r in labels):
                print(f"{LOG} object menu @({cx},{cy}) rows={labels[:8]}")
                got = cand
                break
            m7.dismiss_menus(session)
        results["对象右键菜单含 添加部件"] = "PASS" if got else "FAIL"
        if not got:
            return m7.m7_verdict(results)

        sub = m7.click_menu_row(session, got[0], got[1], "Add Part",
                                nested=True)
        if not sub:
            results["添加部件二级子菜单"] = "FAIL (submenu did not open)"
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)
        _idx, (shwnd, shmenu) = sub
        sub_rows = [l for _i, l in m7.list_menu(shmenu)]
        print(f"{LOG} Add Part submenu rows={sub_rows}")
        load_row = next((r for r in sub_rows
                         if "load" in (r or "").lower()), None)
        results["添加部件二级子菜单（Load.../标准形状）"] = (
            f"PASS ({sub_rows[:4]}...)" if load_row else
            f"FAIL (rows={sub_rows})")
        clicked = (m7.click_menu_row(session, shwnd, shmenu, load_row)
                   is not None) if load_row else False
        if not clicked:
            m7.dismiss_menus(session)
            results["选择 Load..."] = "FAIL"
            return m7.m7_verdict(results)
        results["选择 Load..."] = "PASS"

        dlg = m7.wait_dialog(session.pid, timeout_s=8.0)
        results["弹出文件选择对话框"] = (
            f"PASS ({dlg[1]!r})" if dlg else "FAIL (no dialog)")
        if not dlg:
            return m7.m7_verdict(results)
        edit = export_util.find_edit(dlg[3])
        if edit is None:
            results["文件名输入框"] = "FAIL"
            return m7.m7_verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(PART))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)
        import_util.accept_import_dialog(session, timeout_s=6.0)
        time.sleep(3.0)
        results["选择 part.stl"] = "PASS"

        p1 = Path(args.datadir).parent / "m8x_249_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        st1, names1 = project_facts(p1)
        print(f"{LOG} P1 parts={st1} names={names1}")
        results["part.stl 成为 A 的部件（1 对象 2 部件）"] = (
            f"PASS (parts={st1})" if st1 == [2] else f"FAIL (parts={st1})")
        results["部件名 part.stl（工程配置）"] = (
            "PASS" if any("part.stl" in n for n in names1)
            else f"FAIL (names={names1})")

        rows = tree_rows(session)
        print(f"{LOG} tree rows={rows}")
        part_pt = next((p for t, p in rows
                        if "part" in t.lower()), None)
        parent_pt = rows[0][1] if rows else None
        results["对象树含部件行"] = (
            f"PASS ({part_pt})" if part_pt else f"FAIL (rows={rows})")
        sel_part = sel_parent = False
        if part_pt:
            sx, sy = m7.client(session, *part_pt)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.8)
            info_part = m7.object_info_text(session)
            sel_part = "part.stl" in info_part.lower()
            print(f"{LOG} part row info={info_part[:80]!r}")
        if parent_pt:
            sx, sy = m7.client(session, *parent_pt)
            winutil.force_set_foreground(session.hwnd)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.8)
            info_parent = m7.object_info_text(session)
            sel_parent = ("object name" in info_parent.lower()
                          and "cube" in info_parent.lower())
            print(f"{LOG} parent row info={info_parent[:80]!r}")
        results["部件可独立选中（Part name: part.stl）"] = (
            "PASS" if sel_part else "FAIL")
        results["父对象可选中（含部件）"] = (
            "PASS" if sel_parent else "FAIL")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
