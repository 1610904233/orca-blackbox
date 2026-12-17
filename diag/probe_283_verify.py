#!/usr/bin/env python3
# probe_283_verify.py — verify serpentine color paint coverage + Move X
# repositioning, slice/export WITHOUT Developer mode / no-sparse to read all
# tower geometry and tool-change layers.
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283ver]"


def key_press(vk, hold=0.06):
    from harness import winutil
    winutil.user32.keybd_event(vk, 0, 0, 0)
    time.sleep(hold)
    winutil.user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.08)


def read_position(session):
    import m7_common as m7
    from harness import winutil
    boxes = m7.gizmo_row_boxes(session, "position")
    if not boxes:
        m7.toggle_gizmo_key(session, "position")
        time.sleep(0.6)
        boxes = m7.gizmo_row_boxes(session, "position")
    if not boxes:
        m7.click_slot(session, 1064)
        time.sleep(0.8)
        boxes = m7.gizmo_row_boxes(session, "position")
    if not boxes:
        return None, None
    txt = boxes[0][2]
    m = re.search(r"-?\d+(?:\.\d+)?", txt)
    val = float(m.group()) if m else None
    return val, boxes


def move_x(session, target=175.0):
    import m7_common as m7
    from harness import winutil
    target_txt = str(int(target))
    for attempt in range(4):
        cur, boxes = read_position(session)
        print(f"{LOG} move attempt={attempt} cur={cur} boxes={boxes}")
        if cur is None:
            print(f"{LOG} move: panel did not open")
            return False, None
        if abs(cur - target) <= 0.6:
            # close panel
            m7.click_slot(session, 1064)
            time.sleep(0.6)
            if m7.gizmo_row_boxes(session, "position"):
                m7.toggle_gizmo_key(session, "position")
            return True, cur
        box = boxes[0]
        sx, sy = m7.client(session, box[0], box[1])
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        if attempt == 0:
            winutil.real_click_screen(sx, sy)
        elif attempt == 1:
            winutil.real_click_screen(sx, sy)
            time.sleep(0.08)
            winutil.real_click_screen(sx, sy)
        else:
            winutil.real_click_screen(sx, sy, hold_ms=180)
        time.sleep(0.8)
        # select all + clear with real keyboard
        winutil.user32.keybd_event(0x11, 0, 0, 0)
        time.sleep(0.05)
        key_press(ord("A"), 0.05)
        winutil.user32.keybd_event(0x11, 0, 2, 0)
        time.sleep(0.15)
        key_press(0x08, 0.05)  # backspace
        time.sleep(0.15)
        for ch in target_txt:
            key_press(ord(ch), 0.07)
            time.sleep(0.10)
        time.sleep(0.4)
        try:
            from harness import winutil as wu
            import m7_common as mm
            img = wu.capture_window(session.hwnd)
            # crop_read_cell expects BGR frame
            import cv2
            import numpy as np
            frame = cv2.cvtColor(np.frombuffer(img[2], np.uint8).reshape(
                img[1], img[0], 4), cv2.COLOR_BGRA2BGR)
            print(f"{LOG} move field read="
                  f"{mm.crop_read_cell(frame, box[0], box[1])!r}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} move field read err {exc!r}")
        key_press(0x0D, 0.08)  # Enter
        time.sleep(1.4)
        # reopen and verify
        cur2, boxes2 = read_position(session)
        print(f"{LOG} move after Enter cur={cur2} boxes={boxes2}")
        if cur2 is not None and abs(cur2 - target) <= 0.6:
            m7.click_slot(session, 1064)
            time.sleep(0.6)
            if m7.gizmo_row_boxes(session, "position"):
                m7.toggle_gizmo_key(session, "position")
            return True, cur2
    return False, cur


def main():
    import argparse
    import cv2
    import m7_common as m7
    import m8x_193
    import m8_common as m8
    import probe_283_calib as c283
    import probe_283_combo as pc
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g = Path(args.datadir).parent / "probe283_verify_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        print(f"{LOG} selected={pt}")
        pal_ok, px = m8x_193.open_paint_gizmo(session)
        print(f"{LOG} pal_ok={pal_ok}")
        if not pal_ok:
            return 1
        tiles = m8x_193.palette_tile_points(session)
        target = (174, 193, 0)
        best = min(
            ((t, m8x_193.rgb_dist(m8x_193.region_rgb(session, t, r=3), target)
              if m8x_193.region_rgb(session, t, r=3) else 1e9)
             for t in tiles), key=lambda x: x[1])
        blob = m8x_193.blob_at(session, pt)
        print(f"{LOG} blob={blob} tile={best[0]}")
        pc.paint_serpentine(session, blob, best[0])
        img = m8x_193.region_rgb  # noqa: F841
        try:
            from harness.anchors import capture_bgr
            cv2.imwrite(str(HERE / "artifacts" / "p283ver_painted.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        m8x_193.close_paint_gizmo(session, px)
        time.sleep(1.0)
        ok_mv, cur = move_x(session, 175.0)
        print(f"{LOG} move_x ok={ok_mv} cur={cur}")
        try:
            from harness.anchors import capture_bgr
            cv2.imwrite(str(HERE / "artifacts" / "p283ver_moved.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} moved shot err {exc!r}")
        time.sleep(0.8)
        if c283.slice_export(session, g, "verify"):
            txt = g.read_text(errors="replace")
            gd = pc.parse_full(txt)
            pc.summarize(gd)
            mt = sorted(z for z, t in gd["tools_by_layer"].items()
                        if len(t) > 1)
            print(f"{LOG} 2tool_layers_n={len(mt)} first={mt[:5]} "
                  f"last={mt[-5:]}")
            if mt:
                skipped = [round(0.25 + 0.2 * i, 2) for i in range(
                    max(0, int(round((mt[-1] - 0.25) / 0.2)) + 1))
                    if round(0.25 + 0.2 * i, 2) not in set(mt)]
                print(f"{LOG} skipped_2tool_layers={len(skipped)} "
                      f"{skipped[:20]}")
            if gd["model_xy"]:
                xs0 = min(q[0] for q in gd["model_xy"])
                xs1 = max(q[1] for q in gd["model_xy"])
                print(f"{LOG} model_all_bbox_x={xs0:.1f}..{xs1:.1f}")
            print(f"{LOG} used_filaments={m8.used_filaments(g.read_bytes())}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
