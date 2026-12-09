#!/usr/bin/env python3
# m8x_240_arrange_plate.py — 飞书基线 #240（打印板右键菜单, P1）
# feishu: baseline#240
# 行文: 盘上有 3 个互相重叠的对象 -> 打印板空白处右键 -> 自动摆放（Arrange）
# 预期: 对象被自动排布，两两不重叠、全部位于盘面边界内，无越界
#
# 录像: artifacts/shots/m8x_240_arrange_plate/m8x_240_arrange_plate_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x240]"
# conservative visible-plate client rect on the 1920x1032 maximized layout
PLATE = (930, 360, 1420, 720)
# bottom-right notification stack (collision / object info cards)
WARN = (1520, 755, 1915, 945)


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0]
                or a[3] <= b[1] or b[3] <= a[1])


def _boxes(objs):
    return [(o[2], o[3], o[4], o[5]) for o in objs]


def _overlap_count(objs):
    bs = _boxes(objs)
    n = 0
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            if _overlap(bs[i], bs[j]):
                n += 1
    return n


def clash_warning_count(session):
    """Count the app's own 'is too close to others' clash cards.

    The screen blobs merge while projected objects sit next to each other, so
    they can neither count objects nor prove 3D separation after Arrange. The
    app's collision detector does: it raises one card per clashing object
    before Arrange and clears them once the objects are laid out apart.
    Measured 12-09: pre=2 ('prism12.stl', 'Cube'), post=0."""
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[WARN[1]:WARN[3], WARN[0]:WARN[2]]
    words = mdu.ocr_words_img(crop, scale=3, psm=6)
    txt = " ".join(w[0] for w in words).lower()
    n = txt.count("too close")
    print(f"{LOG} clash cards={n} text={txt[:100]!r}")
    return n


def open_plate_menu(session):
    """Right-click an empty spot ON the plate grid and return (hwnd, hmenu).

    Measured 12-09: the plate menu (Select All/Delete All/Arrange/...) only
    appears for a point inside the bed polygon; x≈490 (the shared bed points)
    is outside and yields the Add-only background menu."""
    import m7_common as m7
    from harness import topbar_util, winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in ((1090, 560), (1050, 600), (1000, 620),
                   (1150, 620), (1050, 650), (1100, 680)):
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.4)
        for _try in range(2):
            winutil.real_right_click_screen(sx, sy)
            found = None
            deadline = time.monotonic() + 4.0
            while time.monotonic() < deadline and not found:
                for m in topbar_util._enum_menu_windows(session.pid):
                    rect, hwnd = m[:4], m[4]
                    if (rect[0] - 30 <= sx <= rect[2] + 30
                            and rect[1] - 30 <= sy <= rect[3] + 30):
                        found = (hwnd, topbar_util.menu_hmenu(hwnd))
                        break
                if not found:
                    time.sleep(0.25)
            if not found:
                print(f"{LOG} plate right-click @({cx},{cy}) try{_try + 1}: "
                      f"no menu")
                time.sleep(0.5)
                continue
            hwnd, hmenu = found
            labels = [l for _i, l in m7.list_menu(hmenu)]
            print(f"{LOG} plate menu @({cx},{cy}) rows={labels}")
            if any("arrange" in (l or "").lower() for l in labels):
                time.sleep(1.5)   # keep the menu visible for the recording
                return hwnd, hmenu
            topbar_util.close_menu_windows(session.pid)
            m7.dismiss_menus(session)
            break
        time.sleep(0.5)
    return None


def add_object(session, shape="cube"):
    import m7_common as m7
    import m8x_158 as c158

    before = m7.model_colored_frac(session)
    objs_before = len(c158.object_blobs(session))
    ok = m7.op_add_primitive(session, shape)
    if not ok:
        ok = m7.context_click_row(
            session, "bed", shape, via="Add Primitive",
            success_fn=lambda: (m7.model_colored_frac(session)
                                > before + 0.0003
                                or len(c158.object_blobs(session))
                                > objs_before),
            label=f"add-{shape}")
    if not ok:
        ok = m7.add_primitive_via_toolbar(session, shape)
    time.sleep(1.2)
    after = m7.model_colored_frac(session)
    return ok and after > before + 0.0003


def object_list_count(session):
    """Count the rows under Plate 1 in the Objects tab (the projected blobs
    merge while the objects overlap, so they cannot count the objects)."""
    import m8x_152 as c152
    from harness import export_util, winutil

    rows = export_util._children_texts(session.hwnd)
    proc = next(((t, r) for t, r, h in rows if t.strip() == "Process"), None)
    adv = next(((t, r) for t, r, h in rows if t.strip() == "Advanced"), None)
    if not (proc and adv):
        return 0
    y0, y1 = proc[1][1] - 8, proc[1][3] + 8

    def _rows(ws):
        plate = next((w for w in ws if w[0].lower() == "plate"), None)
        outside = next((w for w in ws if "outside" in w[0].lower()), None)
        if not plate:
            return []
        lo = plate[2] + 13
        hi = outside[2] - 6 if outside else lo + 160
        return [w for w in ws
                if lo <= w[2] <= hi and w[1] > 20
                and w[0].lower() not in ("plate", "outside")]

    words = c152._ocr_band(session, y1 + 2, 800)
    if not any(w[0].lower() == "plate" or "outside" in w[0].lower()
               for w in words):
        # Not on the Objects page yet. Click its tab only in this state: once
        # the page is active the highlighted label is invisible to OCR and
        # the midpoint fallback lands on the Global sub-tab, which switches
        # the sidebar back to Process (measured 12-09 after Arrange).
        band = c152._ocr_band(session, y0, y1, scale=3)
        objw = next((w for w in band if "bject" in w[0].lower()), None)
        cx = objw[1] + objw[3] // 2 if objw else (proc[1][2] + adv[1][0]) // 2
        cy = objw[2] + objw[4] // 2 if objw else (y0 + y1) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.3)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.2)
        words = c152._ocr_band(session, y1 + 2, 800)

    cand = _rows(words)
    plate = next((w for w in words if w[0].lower() == "plate"), None)
    if plate and not cand:
        # Same collapsed-tree fallback as m8x_152.objects_tab_select: clicking
        # the Plate row expands it and reveals the object rows.
        px = plate[1] + plate[3] // 2
        py = plate[2] + plate[4] // 2
        print(f"{LOG} object list: expand Plate @({px},{py})")
        winutil.user32.SetCursorPos(px, py)
        time.sleep(0.3)
        winutil.real_click_screen(px, py)
        time.sleep(1.2)
        words = c152._ocr_band(session, y1 + 2, 800)
        cand = _rows(words)
    print(f"{LOG} object rows={[(w[0], w[2]) for w in cand]}")
    # Cluster words into rows by y proximity (a row's OCR fragments can sit
    # 1-2 px apart; two tree rows are ~20 px apart).
    ys = []
    for w in sorted(cand, key=lambda w: w[2]):
        if not ys or w[2] - ys[-1] > 10:
            ys.append(w[2])
    return len(ys)


def import_stl(session, path):
    """Third-object channel: File -> Import STL (independent of the bed
    menu / toolbar Add state left dead after two Add Primitive actions)."""
    import ctypes
    import m7_common as m7
    from harness import export_util, import_util, winutil

    m7.dismiss_menus(session)
    dispatched, dlg = m7.file_menu_dispatch(
        session, "stl", expect_dialog=True, via="Import")
    print(f"{LOG} import STL dispatched={dispatched} "
          f"dialog={dlg and dlg[1]!r}")
    if not (dispatched and dlg):
        return False
    edit = export_util.find_edit(dlg[3])
    if edit is None:
        return False
    winutil.select_all(edit)
    winutil.msg_text(edit, str(path))
    ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK
    import_util.accept_import_dialog(session, timeout_s=6.0)
    return True


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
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

        ok1 = add_object(session, "cube")
        frac1 = m7.model_colored_frac(session)
        results["添加对象 1"] = (
            f"PASS (frac={frac1:.3%})" if ok1
            else f"FAIL (frac={frac1:.3%})")
        if not ok1:
            return m7.m7_verdict(results)
        ok2 = add_object(session, "cube")
        frac2 = m7.model_colored_frac(session)
        results["添加对象 2"] = (
            f"PASS (frac={frac2:.3%})" if ok2
            else f"FAIL (frac={frac2:.3%})")
        if not ok2:
            return m7.m7_verdict(results)

        ok3 = import_stl(session, HERE / "fixtures" / "prism12.stl")
        time.sleep(2.0)
        frac3 = m7.model_colored_frac(session)
        objs3 = c158.object_blobs(session)
        print(f"{LOG} import 3: ok={ok3} frac={frac3:.3%} "
              f"objects={len(objs3)}")
        results["添加对象 3（导入 prism12）"] = (
            f"PASS (frac={frac3:.3%}, objects={len(objs3)})"
            if ok3 and (frac3 > frac2 + 0.0002 or len(objs3) >= 3)
            else f"FAIL (ok={ok3}, frac {frac2:.3%}->{frac3:.3%}, "
                 f"objects={len(objs3)})")
        if not results["添加对象 3（导入 prism12）"].startswith("PASS"):
            return m7.m7_verdict(results)

        n_list = object_list_count(session)
        pre = c158.object_blobs(session)
        pre_ov = _overlap_count(pre)
        pre_warn = clash_warning_count(session)
        print(f"{LOG} before Arrange: list_rows={n_list} blobs={len(pre)} "
              f"overlaps={pre_ov} warnings={pre_warn} boxes={_boxes(pre)}")
        results["盘上 3 个对象（前置）"] = (
            f"PASS (list rows={n_list})" if n_list >= 3
            else f"FAIL (list rows={n_list})")
        results["前置重叠/粘连（证据）"] = (
            f"PASS (blobs={len(pre)}, warnings={pre_warn})"
            if n_list >= 3 and pre_warn > 0
            else f"FAIL (blobs={len(pre)}, warnings={pre_warn})")
        if n_list < 3 or pre_warn == 0:
            return m7.m7_verdict(results)

        menu = open_plate_menu(session)
        results["打印板右键菜单含 Arrange"] = "PASS" if menu else "FAIL"
        clicked = False
        if menu:
            hwnd, hmenu = menu
            clicked = m7.click_menu_row(
                session, hwnd, hmenu, "Arrange") is not None
            m7.dismiss_menus(session)
        results["点击 Arrange"] = "PASS" if clicked else "FAIL"
        if not clicked:
            return m7.m7_verdict(results)

        # wait for the re-layout + the app's clash detector to re-evaluate
        post = pre
        post_warn = pre_warn
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            time.sleep(1.0)
            post = c158.object_blobs(session)
            post_warn = clash_warning_count(session)
            print(f"{LOG} after Arrange: objects={len(post)} "
                  f"overlaps={_overlap_count(post)} warnings={post_warn} "
                  f"boxes={_boxes(post)}")
            if _boxes(post) != _boxes(pre) and post_warn == 0:
                break

        n_after = object_list_count(session)
        results["Arrange 后 3 个对象仍在"] = (
            f"PASS (list rows={n_after})" if n_after >= 3
            else f"FAIL (list rows={n_after})")
        results["Arrange 后两两不重叠"] = (
            f"PASS (app clash cards=0)" if post_warn == 0
            else f"FAIL (app clash cards={post_warn})")
        in_bounds = all(PLATE[0] <= x0 and x1 <= PLATE[2]
                        and PLATE[1] <= y0 and y1 <= PLATE[3]
                        for _cx, _cy, x0, y0, x1, y1, *_ in post)
        results["全部位于盘面内"] = (
            "PASS" if in_bounds and post
            else f"FAIL (boxes={_boxes(post)})")
        changed = _boxes(post) != _boxes(pre)
        results["布局发生变化"] = "PASS" if changed else "FAIL (identical boxes)"
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
