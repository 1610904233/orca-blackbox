#!/usr/bin/env python3
# probe_288_calib23.py — create gradient mix, paint Benchy with mixed tile,
# slice/export and inspect echo mixed_* keys and tool usage.
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288w]"


def parse(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for l in txt.splitlines():
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", l.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    print(f"{LOG} echo mixed/dither keys="
          f"{ {k: v for k, v in sorted(echo.items()) if 'mixed' in k or 'dither' in k or 'gradient' in k} }")
    print(f"{LOG} different={echo.get('different_settings_to_system')!r}")
    used = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    print(f"{LOG} used_g={used.group(1) if used else None}")
    # per-layer tool changes / used tools
    cur_layer = -1; cur_tool = None; types = defaultdict(Counter)
    layer_tools = defaultdict(Counter)
    for l in txt.splitlines():
        s = l.strip()
        if s == ";LAYER_CHANGE":
            cur_layer += 1; continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:]; continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1)); continue
        if s.startswith(("G1 ", "G0 ")):
            me = re.search(r"\bE(-?[0-9.]+)", s)
            if me and float(me.group(1)) > 0 and cur_tool is not None:
                layer_tools[cur_layer][cur_tool] += 1
    multi = [(k, dict(v)) for k, v in sorted(layer_tools.items()) if len(v) > 1]
    print(f"{LOG} layers total={cur_layer+1} multi_tool_layers={len(multi)}")
    if multi:
        print(f"{LOG} first multi={multi[:5]}")
        print(f"{LOG} last multi={multi[-5:]}")
    seq = re.findall(r"^T(\d+)\b", txt, re.M)
    print(f"{LOG} tool seq total={len(seq)} counts={Counter(seq)}")
    # tail comment block? count lines
    return echo


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_193
    import m4e_mixing_paint as m4e
    from harness import mix_dialog_util as mdu, import_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe288_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c286.add_benchy(session)
        time.sleep(1.5)
        c286.ensure_two_filaments(session)
        time.sleep(1.0)
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        if dlg:
            mdu.click_tab(session, dlg, "Gradient")
            time.sleep(0.8)
            mdu.click_button(session, dlg, "OK")
            time.sleep(2.0)
        print(f"{LOG} entries={[(a, b) for a, b, _ in mdu.mix_entry_labels(session)]}")
        pt = m7.select_object_strict(session)
        time.sleep(0.8)
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} pal_ok={pal_ok}")
        painted = False
        if pal_ok:
            tiles = m8x_193.palette_tile_points(session)
            print(f"{LOG} tiles={tiles}")
            if tiles:
                tpt = tiles[-1]
                x, y = m4e.client(session, *tpt)
                winutil.user32.SetCursorPos(x, y)
                time.sleep(0.25)
                winutil.real_click_screen(x, y)
                time.sleep(1.0)
                blob = m8x_193.blob_at(session, pt)
                print(f"{LOG} blob={blob}")
                if blob:
                    painted = c286.paint_serpentine(session, blob, tpt)
            m8x_193.close_paint_gizmo(session, px)
        print(f"{LOG} painted={painted}")
        sliced = c286.slice_export(session, g1, "combo")
        print(f"{LOG} slice={sliced} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            parse(g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
