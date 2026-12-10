#!/usr/bin/env python3
# probe_250_tolerance.py — load Add Handy models > Orca Tolerance Test, slice,
# export, and dump the per-layer wall-loop structure (count/bboxes) so the
# #257 compensation deltas can be measured from the gcode.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250tol]"


def wall_loops(txt, z_want, tol=0.05):
    """[(width, height, cx, cy, npoints)] of wall perimeter loops at layer z.
    A loop = chain of consecutive positive-E G1 moves inside a wall TYPE at
    the same layer; a travel (no E) or retraction (E<0) ends the chain."""
    import re
    loops = []
    chain = []
    cur = None
    z = None

    def close():
        nonlocal chain
        if len(chain) >= 8:
            xs = [p[0] for p in chain]
            ys = [p[1] for p in chain]
            loops.append((round(max(xs) - min(xs), 3),
                          round(max(ys) - min(ys), 3),
                          round((max(xs) + min(xs)) / 2, 3),
                          round((max(ys) + min(ys)) / 2, 3), len(chain)))
        chain = []

    for ln in txt.splitlines():
        s = ln.strip()
        if s.startswith(";TYPE:"):
            close()
            cur = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            close()
            try:
                z = float(s[3:])
            except ValueError:
                z = None
            continue
        if not s.startswith("G1 "):
            continue
        if cur not in ("Outer wall", "Inner wall"):
            continue
        if z is None or abs(z - z_want) > tol:
            continue
        m = re.search(r"X(-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)) "
                      r"Y(-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))", s)
        me = re.search(r"E(-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))", s)
        if not m or not me:
            close()
            continue
        if float(me.group(1)) <= 0:
            close()
            continue
        chain.append((float(m.group(1)), float(m.group(2))))
    close()
    loops.sort(key=lambda t: -t[0] * t[1])
    return loops


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_240_arrange_plate as c240
    from m3_common import add_common_args, boot_session, export_and_check, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        menu = c240.open_plate_menu(session)
        if not menu:
            print(f"{LOG} no plate menu")
            return 1
        sub = m7.click_menu_row(session, menu[0], menu[1],
                                "Add Handy models", nested=True)
        if not sub:
            print(f"{LOG} handy submenu failed")
            return 1
        _idx, (shwnd, shmenu) = sub
        ok = m7.click_menu_row(session, shwnd, shmenu, "Tolerance") is not None
        m7.dismiss_menus(session)
        time.sleep(3.0)
        print(f"{LOG} add ok={ok} info={m7.object_info_text(session)[:110]!r}")

        sliced = slice_and_wait(session, model_arrived=True, timeout_s=180)
        g0 = Path(args.datadir).parent / "probe_257_g0.gcode"
        ok_exp, _b = export_and_check(session, g0)
        txt = g0.read_text(errors="replace") if ok_exp else ""
        print(f"{LOG} sliced={sliced} exported={ok_exp} bytes={len(txt)}")
        zs = sorted({float(m.group(1))
                     for m in __import__("re").finditer(r"^;Z:([0-9.]+)",
                                                        txt, 8)})
        print(f"{LOG} layers={len(zs)} first={zs[:4]} last={zs[-2:]}")
        if zs:
            mid = zs[len(zs) // 2]
            for zz in (zs[0], mid):
                print(f"{LOG} z={zz} loops={wall_loops(txt, zz)[:12]}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
