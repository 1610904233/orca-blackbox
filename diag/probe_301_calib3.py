#!/usr/bin/env python3
# probe_301_calib3.py — two Cube primitives positions/overlap check.
import re, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301c]"
def main():
    import argparse
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent; g0=out_dir/"probe301c_g0.gcode"
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube1={c273.add_cube(s)}"); time.sleep(1.5)
        print(f"{LOG} cube2={c273.add_cube(s)}"); time.sleep(1.5)
        print(f"{LOG} info={m7.object_info_text(s)[:200]!r}")
        print(f"{LOG} cents={m7.find_centroids(s,limit=6)}")
        print(f"{LOG} rows={c286.ocr_rows_band(s,430,720,x0=0,x1x=430,scale=3)}")
        sl=c290.slice_export(s,g0,"two")
        print(f"{LOG} sliced={sl} size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists():
            txt=g0.read_text(errors="replace")
            for l in txt.splitlines():
                if "EXCLUDE_OBJECT_DEFINE" in l: print(f"{LOG} DEF {l.strip()[:180]}")
        return 0
    finally:
        s.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
