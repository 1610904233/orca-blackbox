#!/usr/bin/env python3
# probe_301_calib11.py — one session: union -> undo -> intersection -> undo -> difference.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
exec(Path(HERE/"diag/probe_301_calib10.py").read_text(encoding="utf-8").split("def main():")[0].replace('LOG="[p301j]"','LOG="[p301k]"'))
def undo(s):
    from harness import winutil
    winutil.user32.keybd_event(0x11,0,0,0); time.sleep(0.1)
    winutil.user32.keybd_event(0x5A,0,0,0); time.sleep(0.1)
    winutil.user32.keybd_event(0x5A,0,2,0); time.sleep(0.1)
    winutil.user32.keybd_event(0x11,0,2,0); time.sleep(2.0)
def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    s=boot_session(args,model=None)
    try:
        setup(s)
        for name,tabx in (("union",1287),("intersection",1438),("difference",1364)):
            print(f"{LOG} ==== {name} ====")
            do_op(s,name,tabx)
            print(f"{LOG} {name} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
            if name!="difference":
                undo(s)
                print(f"{LOG} after undo {name}: info={m7.object_info_text(s)[:180]!r} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
        print(f"{LOG} alive={s.alive()}")
    finally:
        s.close(); print(f"{LOG} closed")
    return 0
if __name__=="__main__": raise SystemExit(main())
