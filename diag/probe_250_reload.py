#!/usr/bin/env python3
# probe_250_reload.py — structure probe for Feishu #251 (Reload from disk).
# Write a 20mm cube STL, import it, rewrite the file as 30mm, run
# "Reload from disk", check the size. Then delete the file and reload again
# to capture the error shape (dialog/notification).
import math
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250reload]"
SRC = HERE / "artifacts" / "reload_src.stl"
FACES = [
    (0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
    (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3),
]


def write_cube_stl(path, size):
    verts = []
    for x in (-size / 2, size / 2):
        for y in (-size / 2, size / 2):
            for z in (0.0, size):
                verts.append((x, y, z))

    def nrm(a, b, c):
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
             u[0] * v[1] - u[1] * v[0]]
        ln = math.sqrt(sum(q * q for q in n)) or 1.0
        return [q / ln for q in n]

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"orca-blackbox reload fixture".ljust(80, b" "))
        f.write(struct.pack("<I", len(FACES)))
        for idx in FACES:
            a, b, c = (verts[i] for i in idx)
            f.write(struct.pack("<3f", *nrm(a, b, c)))
            for v in (a, b, c):
                f.write(struct.pack("<3f", *v))
            f.write(struct.pack("<H", 0))


def notification_text(session):
    import m7_common as m7
    from harness import mix_dialog_util as mdu
    img = m7.capture_bgr(session)
    crop = img[755:1015, 1520:1915]
    words = mdu.ocr_words_img(crop, scale=3, psm=6)
    return " ".join(w[0] for w in words).lower()


def try_reload(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil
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
        rows = [l for _i, l in m7.list_menu(cand[1])]
        if any("reload" in (r or "").lower() for r in rows):
            print(f"{LOG} object menu @({cx},{cy}) rows={rows[:14]}")
            got = cand
            break
        m7.dismiss_menus(session)
    if not got:
        return False
    idx = m7.click_menu_row(session, got[0], got[1], "Reload from disk")
    m7.dismiss_menus(session)
    print(f"{LOG} reload row idx={idx}")
    time.sleep(2.5)
    dlg = m7.wait_dialog(session.pid, timeout_s=2.5)
    if dlg:
        print(f"{LOG} dialog {dlg[1]!r}")
        m7.click_dialog_button(dlg[3], "ok")
        time.sleep(1.5)
    print(f"{LOG} notify={notification_text(session)[:120]!r}")
    return idx is not None


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
    import m8x_241_auto_orient as c241
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    write_cube_stl(SRC, 20.0)
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c158.import_model(session, SRC)
        time.sleep(3.0)
        p0 = Path(args.datadir).parent / "probe_251_p0.3mf"
        print(f"{LOG} save P0={m7.save_project_as(session, p0)}")
        print(f"{LOG} P0 dims={[i['dims'] for i in c241.parse_project(p0)]}")

        write_cube_stl(SRC, 30.0)
        print(f"{LOG} rewrote {SRC.name} to 30mm")
        print(f"{LOG} reload1={try_reload(session)}")
        p1 = Path(args.datadir).parent / "probe_251_p1.3mf"
        print(f"{LOG} save P1={m7.save_project_as(session, p1)}")
        print(f"{LOG} P1 dims={[i['dims'] for i in c241.parse_project(p1)]}")

        SRC.unlink(missing_ok=True)
        print(f"{LOG} deleted {SRC.name}")
        print(f"{LOG} reload2={try_reload(session)}")
        p2 = Path(args.datadir).parent / "probe_251_p2.3mf"
        print(f"{LOG} save P2={m7.save_project_as(session, p2)}")
        print(f"{LOG} P2 dims={[i['dims'] for i in c241.parse_project(p2)]}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
