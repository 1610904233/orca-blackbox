#!/usr/bin/env python3
# probe_283_devmode.py — enable Preferences > Developer mode and check if
# 'No sparse layers (beta)' appears in Multimaterial (Prime tower) page.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283dev]"
ART = HERE / "artifacts"


def screen_box_mean(x0, y0, x1, y1):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    patch = img[max(0, y0):y1, max(0, x0):x1]
    if not patch.size:
        return None
    return tuple(int(v) for v in patch.reshape(-1, 3).mean(axis=0))


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import winutil, export_util, topbar_util, mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session
    import cv2
    import numpy as np

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.0)
        menu = topbar_util.open_dropdown_menu(session)
        if not menu:
            return 1
        rect, mhwnd, hmenu = menu
        rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
        print(f"{LOG} dropdown rows={rows}")
        idx = next((i for i, l in rows if "preference" in l.lower()), None)
        if idx is None:
            return 1
        mrect = m7._menu_item_rect(mhwnd, hmenu, idx)
        x, y = (mrect[0] + mrect[2]) // 2, (mrect[1] + mrect[3]) // 2
        winutil.user32.SetCursorPos(x, y)
        time.sleep(0.2)
        winutil.real_click_screen(x, y)
        time.sleep(1.5)
        dlg = export_util.wait_toplevel(
            session.pid, lambda c, t, r: c == "#32770", timeout_s=8.0)
        print(f"{LOG} prefs dlg={dlg}")
        if not dlg:
            return 1
        dhwnd, drect = dlg[3], dlg[2]

        def label_rect(text):
            for t, r, ch in export_util._children_texts(dhwnd):
                if t.strip().lower() == text.lower():
                    return r
            return None

        # scroll dialog until Developer mode label visible on screen
        cx = (drect[0] + drect[2]) // 2
        cy = (drect[1] + drect[3]) // 2
        lr = None
        for i in range(90):
            lr = label_rect("Developer mode")
            if i % 5 == 0 or (lr and drect[1] + 30 < (lr[1] + lr[3]) // 2 < drect[3] - 25):
                print(f"{LOG} scroll{i} label_rect={lr}")
            if lr and drect[1] + 30 < (lr[1] + lr[3]) // 2 < drect[3] - 25:
                break
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.08)
            winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
            time.sleep(0.28)
        lr = label_rect("Developer mode")
        print(f"{LOG} final label_rect={lr}")
        if lr:
            # find label 'Developer mode' under section; there are two labels:
            # section header at x668 and checkbox label at x717
            labs = [r for t, r, ch in export_util._children_texts(dhwnd)
                    if t.strip().lower() == "developer mode"]
            print(f"{LOG} dev labels={labs}")
            lab = max(labs, key=lambda r: r[0]) if labs else lr
            px, py = lab[0] - 24, (lab[1] + lab[3]) // 2
            before = screen_box_mean(px - 9, py - 9, px + 9, py + 9)
            print(f"{LOG} dev checkbox @({px},{py}) before={before}")
            winutil.user32.SetCursorPos(px, py)
            time.sleep(0.2)
            winutil.real_click_screen(px, py)
            time.sleep(1.2)
            after = screen_box_mean(px - 9, py - 9, px + 9, py + 9)
            print(f"{LOG} dev checkbox after={after}")
            # any extra dialog?
            for t in winutil.enum_windows():
                h2, p2 = t
                if p2 == session.pid and h2 != dhwnd and \
                        winutil.window_title(h2).strip():
                    cls = winutil.window_class(h2)
                    if cls == "#32770" and winutil.user32.IsWindowVisible(h2):
                        print(f"{LOG} extra dialog cls={cls} "
                              f"title={winutil.window_title(h2)!r} "
                              f"kids={[k for k, _r, _h in export_util._children_texts(h2)][:10]}")
        # screenshot prefs
        try:
            sw, sh, buf = winutil.screen_grab()
            img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                               cv2.COLOR_BGRA2BGR)
            x0, y0, x1, y1 = drect
            cv2.imwrite(str(ART / "p283_dev_prefs.png"),
                        img[max(0, y0):min(sh, y1), max(0, x0):min(sw, x1)])
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        winutil.close_window(dhwnd)
        time.sleep(1.2)
        # close any extra dialog if left
        for h2, p2 in winutil.enum_windows():
            if p2 == session.pid and h2 != session.hwnd and \
                    winutil.window_class(h2) == "#32770" and \
                    winutil.user32.IsWindowVisible(h2):
                winutil.close_window(h2)
                time.sleep(0.6)
        # check Multimaterial page for No sparse layers row
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.5)
        c238.switch_to_prepare(session)
        time.sleep(1.2)
        pp_ok = pp_ensure_advanced(session)
        print(f"{LOG} advanced={pp_ok} "
              f"st={__import__('harness.process_panel', fromlist=['x']).advanced_on(session)}")
        print(f"{LOG} tab={__import__('harness.process_panel', fromlist=['x']).click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        y, txt = c283.find_row(
            session, lambda t: "sparse" in t and "infill" not in t,
            max_down=30)
        print(f"{LOG} no_sparse row y={y} txt={txt!r}")
        try:
            cv2.imwrite(str(ART / "p283_dev_mm.png"), capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} mm shot err {exc!r}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


def pp_ensure_advanced(session):
    from harness import process_panel as pp
    return pp.ensure_advanced(session, want=True)


if __name__ == "__main__":
    raise SystemExit(main())
