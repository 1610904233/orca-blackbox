#!/usr/bin/env python3
# m8x_241_auto_orient.py — 飞书基线 #241（打印板右键菜单, P1）
# feishu: baseline#241
# 行文: 盘上有 2 个朝向不佳的对象 -> 打印板空白处右键 -> 自动朝向
# 预期: 对象朝向被自动调整（竖直摆放改为平放），朝向与调整前不同且贴盘面积增大
#
# 前置构造：fixtures/auto_orient_tilt.stl（20 mm 立方体绕 X 倾斜 30°，最低处是
# 一条棱，贴盘面积 0），导入两次 = 2 个朝向不佳的对象。
# 断言通道：Save Project As 的 3mf（build item 变换 + 网格）解析出世界坐标
# AABB 与「贴盘面积」（与最低 z 共面的三角形面积和）——比屏幕投影确定。
#
# 录像: artifacts/shots/m8x_241_auto_orient/m8x_241_auto_orient_run.mp4
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x241]"
FIXTURE = HERE / "fixtures" / "auto_orient_tilt.stl"


def _mat(spec):
    if not spec:
        return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0],
                [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
    v = [float(x) for x in spec.split()]
    return [v[0:3] + [0.0], v[3:6] + [0.0], v[6:9] + [0.0], v[9:12] + [1.0]]


def _mul(a, b):
    """Row-vector convention: v' = v @ a @ b."""
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
            for i in range(4)]


def _apply(v, m):
    x, y, z = v
    return (x * m[0][0] + y * m[1][0] + z * m[2][0] + m[3][0],
            x * m[0][1] + y * m[1][1] + z * m[2][1] + m[3][1],
            x * m[0][2] + y * m[1][2] + z * m[2][2] + m[3][2])


def parse_project(path):
    """Per build item: world AABB dims, bed-contact area (triangles coplanar
    with the lowest z) and min z. Handles mesh objects and component
    assemblies/composites, including Bambu/Orca's production extension where
    a component points at a separate 3D/Objects/*.model file via p:path."""
    import zipfile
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

    def ln(tag):
        return tag.rsplit("}", 1)[-1]

    def attr(el, local):
        for k, v in el.attrib.items():
            if k.rsplit("}", 1)[-1] == local:
                return v
        return None

    objs = {}  # (model file, object id) -> element
    for fname, rt in roots.items():
        stack = [rt]
        while stack:
            el = stack.pop()
            for ch in el:
                if ln(ch.tag) == "object":
                    objs[(fname, ch.get("id"))] = ch
                stack.append(ch)

    items = []
    stack = [roots[root_name]]
    while stack:
        el = stack.pop()
        for ch in el:
            if ln(ch.tag) == "item" and ln(el.tag) == "build":
                items.append(ch)
            stack.append(ch)

    def collect(fname, obj_id, after, parts):
        el = objs.get((fname, obj_id))
        if el is None:
            return
        for ch in el:
            n = ln(ch.tag)
            if n == "mesh":
                verts, tris = [], []
                for sub in ch:
                    sn = ln(sub.tag)
                    if sn == "vertices":
                        for v in sub:
                            verts.append((float(v.get("x")),
                                          float(v.get("y")),
                                          float(v.get("z"))))
                    elif sn == "triangles":
                        for t in sub:
                            tris.append((int(t.get("v1")), int(t.get("v2")),
                                         int(t.get("v3"))))
                parts.append((verts, tris, after))
            elif n == "components":
                for c in ch:
                    if ln(c.tag) != "component":
                        continue
                    path = attr(c, "path")
                    target = fname
                    if path:
                        target = path.lstrip("/")
                    m = _mat(attr(c, "transform") or attr(c, "matrix"))
                    collect(target, c.get("objectid"), _mul(m, after), parts)

    out = []
    for it in items:
        parts = []
        collect(root_name, it.get("objectid"), _mat(it.get("transform")),
                parts)
        verts, tris = [], []
        for vs, ts, m in parts:
            base = len(verts)
            verts.extend(_apply(v, m) for v in vs)
            tris.extend((a + base, b + base, c + base) for a, b, c in ts)
        if not verts or not tris:
            continue
        min_z = min(v[2] for v in verts)
        contact = 0.0
        for a, b, c in tris:
            pa, pb, pc = verts[a], verts[b], verts[c]
            if max(pa[2], pb[2], pc[2]) <= min_z + 0.02:
                ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
                vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
                cx = uy * vz - uz * vy
                cy = uz * vx - ux * vz
                cz = ux * vy - uy * vx
                contact += 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
        dims = tuple(round(max(v[i] for v in verts)
                           - min(v[i] for v in verts), 2) for i in range(3))
        out.append({"dims": dims, "contact": round(contact, 1),
                    "min_z": round(min_z, 3)})
    return out


def save_project(session, path):
    import m7_common as m7
    path = Path(path)
    if path.exists():
        path.unlink()
    return m7.save_project_as(session, path)


def object_rows(session):
    """Count object rows under Plate 1 in the Objects tab.

    The Plate row becomes unreadable to OCR once it is selected (clicking it
    to expand highlights it), so the row window falls back to search-box ->
    Outside and counts only y-clusters that contain a real name token. A
    stray '1' from the (unreadable) Plate row is a digit-only cluster and is
    dropped."""
    import m8x_152 as c152
    from harness import export_util, winutil

    rows = export_util._children_texts(session.hwnd)
    proc = next(((t, r) for t, r, h in rows if t.strip() == "Process"), None)
    adv = next(((t, r) for t, r, h in rows if t.strip() == "Advanced"), None)
    if not (proc and adv):
        return 0
    y0, y1 = proc[1][1] - 8, proc[1][3] + 8

    def tree_words(session, ty0, ty1):
        """Tree-band OCR, psm 3 + psm 11 union. psm 3 drops short rows
        ('Cube' at conf 96 becomes invisible); psm 11 reads them but is
        sparse — the union keeps both long and short object names."""
        from harness import mix_dialog_util as mdu
        from harness.anchors import capture_bgr
        img = capture_bgr(session)
        crop = img[ty0:ty1, 0:430]
        out = []
        for psm in (3, 11):
            out += [(w[0], w[1], w[2] + ty0, w[3], w[4])
                    for w in mdu.ocr_words_img(crop, scale=3, psm=psm)]
        return out

    def count(words):
        outside = next((w for w in words if "outside" in w[0].lower()), None)
        if not outside:
            return 0, None
        # The Plate row must be ABOVE Outside: once selected it is unreadable
        # and the only 'plate' token left is the 'Plate Settings' header far
        # below, which would invert the row window (measured 17:55).
        plate = next((w for w in words
                      if w[2] < outside[2]
                      and (w[0].lower() == "plate"
                           or w[0].lower().startswith("plate "))), None)
        search = next((w for w in words if w[0].lower() == "search"), None)
        hi = outside[2] - 6
        if plate:
            lo = plate[2] + 13
        elif search:
            lo = search[2] + 16
        else:
            lo = hi - 120
        cand = [w for w in words if lo <= w[2] <= hi and w[1] > 20]
        clusters = []
        for w in sorted(cand, key=lambda w: w[2]):
            if not clusters or w[2] - clusters[-1][-1][2] > 10:
                clusters.append([w])
            else:
                clusters[-1].append(w)
        named = [cl for cl in clusters
                 if any(any(ch.isalpha() for ch in w[0]) and len(w[0]) >= 3
                        for w in cl)]
        if not named and cand:
            print(f"{LOG} rows: no named cluster in [{lo},{hi}] "
                  f"cand={[(w[0], w[2]) for w in cand]}")
        return len(named), plate

    words = tree_words(session, y1 + 2, 800)
    if not any(w[0].lower() == "plate" or "outside" in w[0].lower()
               for w in words):
        # Not on the Objects page yet: only then click its tab (the active
        # label is invisible to OCR; a fallback click hits Global).
        band = c152._ocr_band(session, y0, y1, scale=3)
        objw = next((w for w in band if "bject" in w[0].lower()), None)
        cx = objw[1] + objw[3] // 2 if objw else (proc[1][2] + adv[1][0]) // 2
        cy = objw[2] + objw[4] // 2 if objw else (y0 + y1) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.3)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.2)
        words = tree_words(session, y1 + 2, 800)

    n, plate = count(words)
    if n == 0 and plate:
        px = plate[1] + plate[3] // 2
        py = plate[2] + plate[4] // 2
        print(f"{LOG} object list: expand Plate @({px},{py})")
        winutil.user32.SetCursorPos(px, py)
        time.sleep(0.3)
        winutil.real_click_screen(px, py)
        time.sleep(1.2)
        words = tree_words(session, y1 + 2, 800)
        n, _plate2 = count(words)
    print(f"{LOG} object rows={n} (plate_anchor={bool(plate)})")
    return n


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_240_arrange_plate as c240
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

        ok1 = c240.import_stl(session, FIXTURE)
        time.sleep(2.4)
        n1 = object_rows(session)
        print(f"{LOG} import 1: ok={ok1} rows={n1}")
        results["导入对象 1"] = (
            f"PASS (rows={n1})" if ok1 and n1 >= 1
            else f"FAIL (ok={ok1}, rows={n1})")
        if not results["导入对象 1"].startswith("PASS"):
            return m7.m7_verdict(results)

        ok2 = c240.import_stl(session, FIXTURE)
        time.sleep(2.4)
        n2 = object_rows(session)
        print(f"{LOG} import 2: ok={ok2} rows={n2}")
        results["导入对象 2"] = (
            f"PASS (rows={n2})" if ok2 and n2 >= 2
            else f"FAIL (ok={ok2}, rows={n2})")
        if not results["导入对象 2"].startswith("PASS"):
            return m7.m7_verdict(results)

        results["盘上 2 个对象（前置）"] = (
            f"PASS (rows={n2})" if n2 >= 2 else f"FAIL (rows={n2})")

        pre_path = Path(args.datadir).parent / "m8x_241_pre.3mf"
        if not save_project(session, pre_path):
            results["保存前置工程"] = "FAIL (save dialog/file)"
            return m7.m7_verdict(results)
        pre = parse_project(pre_path)
        print(f"{LOG} pre project: {pre}")
        pre_contact_ok = (len(pre) == 2 and all(p["contact"] < 5 for p in pre))
        pre_tilted = (len(pre) == 2
                      and all(max(p["dims"]) > 25 for p in pre))
        results["前置朝向不佳（贴盘面积≈0）"] = (
            f"PASS (contact={[p['contact'] for p in pre]}, "
            f"dims={[p['dims'] for p in pre]})"
            if pre_contact_ok and pre_tilted
            else f"FAIL (parsed={pre})")
        if not (pre_contact_ok and pre_tilted):
            return m7.m7_verdict(results)

        menu = c240.open_plate_menu(session)
        has_row = False
        if menu:
            hwnd, hmenu = menu
            labels = [l for _i, l in m7.list_menu(hmenu)]
            has_row = any("auto rotate" in (l or "").lower() for l in labels)
            print(f"{LOG} plate menu rows={labels}")
        results["打印板右键菜单含 自动朝向"] = "PASS" if has_row else "FAIL"

        clicked = False
        if has_row:
            clicked = m7.click_menu_row(
                session, hwnd, hmenu, "Auto Rotate") is not None
        if menu:
            m7.dismiss_menus(session)
        results["点击 自动朝向"] = "PASS" if clicked else "FAIL"
        if not clicked:
            return m7.m7_verdict(results)
        time.sleep(2.5)

        post_path = Path(args.datadir).parent / "m8x_241_post.3mf"
        if not save_project(session, post_path):
            results["保存后置工程"] = "FAIL (save dialog/file)"
            return m7.m7_verdict(results)
        post = parse_project(post_path)
        print(f"{LOG} post project: {post}")

        results["自动朝向后 2 个对象仍在"] = (
            f"PASS ({len(post)})" if len(post) == 2
            else f"FAIL (parsed={len(post)})")
        pre_dims = sorted(p["dims"] for p in pre)
        post_dims = sorted(p["dims"] for p in post)
        results["朝向发生变化"] = (
            f"PASS ({pre_dims} -> {post_dims})" if pre_dims != post_dims
            else f"FAIL (identical {post_dims})")
        post_contacts = sorted(p["contact"] for p in post)
        pre_contacts = sorted(p["contact"] for p in pre)
        contact_up = (len(post_contacts) == len(pre_contacts) and all(
            a > b + 250 for a, b in zip(post_contacts, pre_contacts)))
        results["贴盘面积增大"] = (
            f"PASS ({pre_contacts} -> {post_contacts})" if contact_up
            else f"FAIL ({pre_contacts} -> {post_contacts})")
        on_bed = len(post) == 2 and all(abs(p["min_z"]) <= 0.5 for p in post)
        results["对象贴盘（min_z≈0）"] = (
            "PASS" if on_bed
            else f"FAIL (min_z={[p['min_z'] for p in post]})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
