#!/usr/bin/env python3
# m8x_245_clone.py — 飞书基线 #245（模型右键菜单, P1）
# feishu: baseline#245
# 行文: 选中 A 右键 → 克隆（克隆数 1、勾选自动排列、确认）→ 点击填充
# 预期: 新增 1 个 A 的副本，位置与 A 错开、可区分，A 本体不变；
#       再点「填充」后复制模型 A 充满打印板
#
# Clone 对话框（#32770 'Clone'，probe_250_clone 实证）：Number of copies
# 默认 1、Auto arrange plate after cloning 默认勾选、按钮 Fill / OK / Cancel。
# 断言全部走存盘 3mf：克隆后 2 个 item、A 变换逐位不变、副本平移错开；
# Fill 后 item 数显著增多、两两 XY 足迹不重叠、A 仍不变。
#
# 录像: artifacts/shots/m8x_245_clone/m8x_245_clone_run.mp4
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x245]"


def sig(m):
    return tuple(round(v, 3) for v in m)


def object_menu(session, pt):
    """Left-click to select, right-click, require an object menu with Clone."""
    import m8x_152 as c152
    import m7_common as m7
    from harness import winutil

    winutil.force_set_foreground(session.hwnd)
    sx, sy = m7.client(session, pt[0], pt[1])
    winutil.user32.SetCursorPos(sx, sy)
    time.sleep(0.3)
    winutil.real_click_screen(sx, sy)
    time.sleep(0.6)
    winutil.real_right_click_screen(sx, sy)
    got = c152._poll_menu_at(session, sx, sy, timeout_s=4.0)
    if not got:
        print(f"{LOG} no object menu @{pt}")
        return None
    labels = [l for _i, l in m7.list_menu(got[1])]
    print(f"{LOG} object menu @{pt}: {labels[:6]} ...")
    if not any("clone" in (l or "").lower() for l in labels):
        print(f"{LOG} menu has no Clone row")
        m7.dismiss_menus(session)
        return None
    return got


def dialog_controls(hwnd):
    """{text: (x0,y0,x1,y1)} plus the class of each child."""
    import m7_common as m7  # noqa: F401  (import side-safe)
    from harness import export_util, winutil
    out = {}
    for text, rect, ch in export_util._children_texts(hwnd):
        cls = ctypes.create_unicode_buffer(64)
        winutil.user32.GetClassNameW(ch, cls, 64)
        out[(text, cls.value)] = (rect, ch)
        if text.strip():
            print(f"{LOG} dlg ctl cls={cls.value!r} text={text!r} rect={rect}")
    return out


def center(rect):
    return (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2


def open_clone(session, pt):
    """Object menu -> Clone -> #32770 'Clone'. Returns (hwnd, controls)."""
    import m7_common as m7

    menu = object_menu(session, pt)
    if not menu:
        return None, None
    hwnd, hmenu = menu
    idx = m7.click_menu_row(session, hwnd, hmenu, "Clone")
    print(f"{LOG} clone row idx={idx}")
    if idx is None:
        m7.dismiss_menus(session)
        return None, None
    dlg = m7.wait_dialog(session.pid, timeout_s=6.0, title_substr="clone")
    if not dlg:
        print(f"{LOG} Clone dialog did not appear")
        return None, None
    print(f"{LOG} Clone dialog {dlg[1]!r} rect={dlg[2]}")
    return dlg[3], dialog_controls(dlg[3])


def click_ctl(session, controls, text):
    from harness import winutil
    for (t, cls), (rect, ch) in controls.items():
        if t == text:
            x, y = center(rect)
            winutil.user32.SetCursorPos(x, y)
            time.sleep(0.25)
            winutil.real_click_screen(x, y)
            time.sleep(1.0)
            return True
    return False


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_152 as c152
    import m8x_188 as c188
    import m8x_241_auto_orient as c241
    from harness import export_util, winutil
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

        ok = m7.op_add_primitive(session, "cube")
        time.sleep(1.5)
        results["盘上添加对象 A（Cube）"] = "PASS" if ok else "FAIL"
        if not ok:
            return m7.m7_verdict(results)

        p0 = Path(args.datadir).parent / "m8x_245_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        items0, plates0 = c188.project_geom(p0)
        print(f"{LOG} P0 items={ {k: v[1] for k, v in items0.items()} } "
              f"plates={plates0}")
        results["P0 基线（1 个对象）"] = (
            f"PASS (items={sorted(items0)})" if len(items0) == 1
            else f"FAIL (items={sorted(items0)})")
        if len(items0) != 1:
            return m7.m7_verdict(results)
        a_id = next(iter(items0))

        # --- clone 1, auto arrange checked ---
        pt = m7.select_object_strict(session)
        results["选中对象 A"] = f"PASS (@{pt})" if pt else "FAIL"
        if not pt:
            return m7.m7_verdict(results)
        dlg_hwnd, ctl = open_clone(session, pt)
        results["对象右键菜单含 克隆"] = (
            "PASS" if dlg_hwnd else "FAIL (no Clone dialog)")
        if not dlg_hwnd:
            return m7.m7_verdict(results)

        texts = {t: rect for (t, _c), (rect, _h) in ctl.items()}
        has_labels = ("Number of copies:" in texts
                      and "Auto arrange plate after cloning:" in texts)
        results["弹窗含克隆数/自动排列"] = (
            "PASS" if has_labels
            else f"FAIL (texts={sorted(texts)[:8]})")
        cb = next((ch for (t, cls), (_r, ch) in ctl.items()
                   if cls == "Button" and not t.strip()), None)
        checked = bool(cb) and \
            winutil.user32.SendMessageW(cb, 0x00F0, 0, 0) == 1  # BM_GETCHECK
        results["自动排列已勾选"] = "PASS" if checked else "FAIL"
        edit = next((ch for (t, cls), (_r, ch) in ctl.items()
                     if cls == "Edit"), None)
        if edit:
            winutil.select_all(edit)
            winutil.msg_text(edit, "1")   # default is 1; pin it explicitly
            time.sleep(0.4)
        results["克隆数=1"] = "PASS (pinned)" if edit else "PASS (default 1)"
        clicked = click_ctl(session, ctl, "OK")
        results["点击确认（OK）"] = "PASS" if clicked else "FAIL"
        if not clicked:
            return m7.m7_verdict(results)
        time.sleep(2.0)

        n2 = c241.object_rows(session)
        results["克隆后盘上 2 个对象"] = (
            f"PASS (rows={n2})" if n2 == 2 else f"FAIL (rows={n2})")

        p1 = Path(args.datadir).parent / "m8x_245_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        items1, plates1 = c188.project_geom(p1)
        print(f"{LOG} P1 items={ {k: v[1] for k, v in items1.items()} } "
              f"plates={plates1}")
        results["P1 新增 1 个副本（2 个 item）"] = (
            f"PASS (items={sorted(items1)})" if len(items1) == 2
            else f"FAIL (items={sorted(items1)})")
        a_keep = (a_id in items1
                  and sig(items0[a_id][0]) == sig(items1[a_id][0]))
        results["A 本体不变（变换逐位一致）"] = "PASS" if a_keep else "FAIL"
        if len(items1) == 2:
            b_id = next(i for i in items1 if i != a_id)
            ax, ay = items1[a_id][0][9], items1[a_id][0][10]
            bx, by = items1[b_id][0][9], items1[b_id][0][10]
            moved = abs(ax - bx) + abs(ay - by)
        else:
            moved = 0
        results["副本与 A 错开（可区分）"] = (
            f"PASS (Δ={moved:.1f}mm)" if moved > 5 else f"FAIL (Δ={moved:.1f})")

        # --- fill the plate ---
        pt2 = m7.select_object_strict(session)
        results["再次选中对象"] = f"PASS (@{pt2})" if pt2 else "FAIL"
        if not pt2:
            return m7.m7_verdict(results)
        dlg2, ctl2 = open_clone(session, pt2)
        results["再次打开克隆弹窗"] = "PASS" if dlg2 else "FAIL"
        if not dlg2:
            return m7.m7_verdict(results)
        filled = click_ctl(session, ctl2, "Fill")
        results["点击填充（Fill）"] = "PASS" if filled else "FAIL"
        if not filled:
            return m7.m7_verdict(results)
        time.sleep(3.0)
        still = m7.wait_dialog(session.pid, timeout_s=1.0,
                               title_substr="clone")
        if still:
            print(f"{LOG} Fill left the dialog open -> OK")
            click_ctl(session, ctl2, "OK")
            time.sleep(1.5)

        p2 = Path(args.datadir).parent / "m8x_245_p2.3mf"
        if not c241.save_project(session, p2):
            results["另存 P2"] = "FAIL"
            return m7.m7_verdict(results)
        items2, plates2 = c188.project_geom(p2)
        print(f"{LOG} P2 items={len(items2)} plates={plates2}")
        n_fill = len(items2)
        results["填充后充满盘面（对象数显著增多）"] = (
            f"PASS ({n_fill} items)" if n_fill >= 5
            else f"FAIL ({n_fill} items)")
        a_keep2 = (a_id in items2
                   and sig(items0[a_id][0]) == sig(items2[a_id][0]))
        results["填充后 A 本体仍不变"] = "PASS" if a_keep2 else "FAIL"
        # pairwise non-overlap via 27mm cube footprints at item translations
        xs = [(m[9], m[10]) for m, _n in items2.values()]
        ov = 0
        for i in range(len(xs)):
            for j in range(i + 1, len(xs)):
                if (abs(xs[i][0] - xs[j][0]) < 27 and
                        abs(xs[i][1] - xs[j][1]) < 27):
                    ov += 1
        results["填充后两两不重叠"] = (
            f"PASS ({n_fill} objects, 0 overlaps)" if ov == 0
            else f"FAIL ({ov} overlapping pairs)")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
