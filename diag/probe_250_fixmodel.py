#!/usr/bin/env python3
# probe_250_fixmodel.py — structure probe for Feishu #246 (模型右键「Fix Model」).
# Import fixtures/broken_cube_hole.stl (10 tris, 4 boundary edges), dump the
# Fix Model dialog flow, mesh stats before/after, and whether the model slices.
import ctypes
import struct
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250fix]"
BROKEN = HERE / "fixtures" / "broken_cube_hole.stl"


def mesh_stats(path):
    """[(model file, n_tris, n_boundary_edges, n_nonmanifold_edges)]."""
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
                        vs.append((round(float(v.get("x")), 3),
                                   round(float(v.get("y")), 3),
                                   round(float(v.get("z")), 3)))
                elif ln(sub.tag) == "triangles":
                    for t in sub:
                        tris.append((int(t.get("v1")), int(t.get("v2")),
                                     int(t.get("v3"))))
            edges = Counter()
            for a, b, c in tris:
                for u, v in ((a, b), (b, c), (c, a)):
                    edges[tuple(sorted((u, v)))] += 1
            out.append((name, len(tris),
                        sum(1 for k in edges.values() if k == 1),
                        sum(1 for k in edges.values() if k > 2)))
    return out


def top_windows(pid):
    import ctypes.wintypes as wt
    from harness import winutil
    user32 = winutil.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                     ctypes.c_void_p)
    out = []

    def cb(h, _lp):
        tid = wt.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(tid))
        if tid.value != pid or not user32.IsWindowVisible(h):
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls, 64)
        txt = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(h, txt, 200)
        rc = wt.RECT()
        user32.GetWindowRect(h, ctypes.byref(rc))
        out.append((h, cls.value, txt.value,
                    (rc.left, rc.top, rc.right, rc.bottom)))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_152 as c152
    from harness import export_util, mix_dialog_util as mdu, winutil
    from m3_common import add_common_args, boot_session
    import m8x_158 as c158

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} empty frac={m7.model_colored_frac(session):.3%}")
        c158.import_model(session, BROKEN)
        time.sleep(3.0)
        print(f"{LOG} after import frac={m7.model_colored_frac(session):.3%}")

        p0 = Path(args.datadir).parent / "probe_246_p0.3mf"
        if p0.exists():
            p0.unlink()
        print(f"{LOG} save P0={m7.save_project_as(session, p0)}")
        print(f"{LOG} P0 mesh={mesh_stats(p0)}")

        # notification area (bottom-right): warnings/errors?
        img = m7.capture_bgr(session)
        crop = img[755:945, 1520:1915]
        words = mdu.ocr_words_img(crop, scale=3, psm=6)
        print(f"{LOG} notify: {' '.join(w0 for w0, *_ in words)}")

        print(f"{LOG} info before: {m7.object_info_text(session)[:120]!r}")

        # The broken cube renders as a white wireframe at the plate centre;
        # select_object_strict's blob vote picks the info panel instead
        # (measured 18:14: clicked (1649,942)). Scan centre points instead.
        got = None
        for cx, cy in ((1173, 536), (1173, 520), (1160, 530), (1185, 530),
                       (1173, 550), (1150, 545), (1195, 545)):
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
            rows = [l for _i, l in m7.list_menu(cand[1])]
            if any("fix model" in (r or "").lower() for r in rows):
                print(f"{LOG} object menu @({cx},{cy}) rows={rows[:8]} ...")
                got = cand
                break
            print(f"{LOG} @({cx},{cy}) non-object menu {rows[:4]}")
            m7.dismiss_menus(session)
        if not got:
            print(f"{LOG} no object menu")
            return 1
        idx = m7.click_menu_row(session, got[0], got[1], "Fix Model")
        print(f"{LOG} fix-model row idx={idx}")
        if idx is None:
            m7.dismiss_menus(session)
            return 1
        time.sleep(3.0)
        for h, cls, title, rect in top_windows(session.pid):
            print(f"{LOG} TOP hwnd={h:#x} cls={cls!r} title={title!r} "
                  f"rect={rect}")
            if h == session.hwnd:
                continue
            w, hh = rect[2] - rect[0], rect[3] - rect[1]
            if 120 <= w <= 900 and 60 <= hh <= 700:
                cap = winutil.capture_window(h)
                if not cap:
                    continue
                cw, ch, bgra = cap
                import numpy as np
                im = np.frombuffer(bgra, np.uint8).reshape(ch, cw, 4)[:, :, :3]
                wds = mdu.ocr_words_img(im, scale=3, psm=6)
                print(f"{LOG} dialog OCR {title!r} {cw}x{ch}: "
                      f"{[w0 for w0, *_ in wds]}")
                for t, r, k in export_util._children_texts(h):
                    cls_buf = ctypes.create_unicode_buffer(64)
                    winutil.user32.GetClassNameW(k, cls_buf, 64)
                    print(f"{LOG}   dlg ctl cls={cls_buf.value!r} "
                          f"text={t!r} rect={r}")
                # confirm any OK/Yes to close the result dialog
                import numpy as _np  # noqa: F401
                for t, r, k in export_util._children_texts(h):
                    if t.strip().lower() in ("ok", "yes", "确定", "关闭"):
                        x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                        winutil.user32.SetCursorPos(x, y)
                        time.sleep(0.2)
                        winutil.real_click_screen(x, y)
                        print(f"{LOG} clicked dialog {t!r} @({x},{y})")
                        time.sleep(1.0)
                        break
        time.sleep(2.0)
        print(f"{LOG} info after: {m7.object_info_text(session)[:120]!r}")

        p1 = Path(args.datadir).parent / "probe_246_p1.3mf"
        if p1.exists():
            p1.unlink()
        print(f"{LOG} save P1={m7.save_project_as(session, p1)}")
        print(f"{LOG} P1 mesh={mesh_stats(p1)}")

        from m3_common import slice_and_wait
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=90)
        print(f"{LOG} slice done={sliced}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
