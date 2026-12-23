#!/usr/bin/env python3
# probe_301_calib15.py — undo assemble, move plain cube to155, reassemble, difference/intersection.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301o]"
def main():
    import argparse
    import m7_common as m7
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_301_subdivide_boolean_smoke as t
    from harness import winutil
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    s=boot_session(args,model=None)
    try:
        print(f"{LOG} setup={t.setup_two_cubes(s)}")
        print(f"{LOG} subdiv={t.subdivide_left_cube(s)['ok']}")
        print(f"{LOG} assemble={t.assemble(s)[0]} info={t.info_fields(s)}")
        t.undo(s); time.sleep(1.0)
        rows=c286.ocr_rows_band(s,550,720,x0=0,x1x=430,scale=3); print(f"{LOG} after undo rows={rows}")
        cubes=[y for y,txt in rows if 'cube' in txt.lower()]
        found=None
        for y in cubes:
            winutil.real_click_screen(60,y); time.sleep(0.8)
            cur,boxes=c283.read_position(s); print(f"{LOG} click y={y} cur={cur}")
            if cur is not None and abs(cur-150)<2: found=cur; break
        print(f"{LOG} plain={found} move={c283.move_x(s,155)}"); time.sleep(0.8)
        print(f"{LOG} reassemble={t.assemble(s)[0]} info={t.info_fields(s)}")
        r=t.do_boolean(s,"difference"); print(f"{LOG} difference info={r['info']} words={r['words']}")
        if t.panel_visible(s): t.press_key(0x1B); time.sleep(0.5)
        t.undo(s); time.sleep(1.0)
        print(f"{LOG} after undo diff info={t.info_fields(s)} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
        r=t.do_boolean(s,"intersection"); print(f"{LOG} intersection info={r['info']}")
        print(f"{LOG} alive={s.alive()}")
    finally:
        s.close(); print(f"{LOG} closed")
    return 0
if __name__=="__main__": raise SystemExit(main())
