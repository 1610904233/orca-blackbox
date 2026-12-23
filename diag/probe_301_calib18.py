#!/usr/bin/env python3
# probe_301_calib18.py — move plain cube 150->145 (17mm overlap) with part clicks.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301r]"
def main():
    import argparse
    import m8x_286_flush_destination_combo as c286
    import m8x_301_subdivide_boolean_smoke as t
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    s=boot_session(args,model=None)
    try:
        print(f"{LOG} setup={t.setup_two_cubes(s)}")
        print(f"{LOG} subdiv={t.subdivide_left_cube(s)['ok']}")
        print(f"{LOG} assemble={t.assemble(s)[0]} info={t.info_fields(s)}")
        t.undo(s); time.sleep(1.0)
        print(f"{LOG} move={t.move_plain_to(s,145.0)}")
        print(f"{LOG} reassemble={t.assemble(s)[0]} info={t.info_fields(s)}")
        t.CUBE_L=(1155,527); t.CUBE_R=(1205,527)
        r=t.do_boolean(s,"difference"); print(f"{LOG} difference info={r['info']} words={r['words']}")
        res=t.inspect_children(s,"difference") if hasattr(t,"inspect_children") else None
        print(f"{LOG} inspect diff={res}")
        t.close_panel(s); t.undo(s); t.close_panel(s); time.sleep(0.8)
        print(f"{LOG} after undo diff info={t.info_fields(s)}")
        r=t.do_boolean(s,"intersection"); print(f"{LOG} intersection info={r['info']} words={r['words']}")
        res=t.inspect_children(s,"intersection") if hasattr(t,"inspect_children") else None
        print(f"{LOG} inspect inter={res}")
        print(f"{LOG} alive={s.alive()}")
    finally:
        s.close(); print(f"{LOG} closed")
    return 0
if __name__=="__main__": raise SystemExit(main())
