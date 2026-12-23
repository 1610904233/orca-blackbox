#!/usr/bin/env python3
# probe_301_calib12.py — move one assembly child before difference/intersection.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301l]"
def main():
    import argparse
    import m7_common as m7
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_301_subdivide_boolean_smoke as t
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    s=boot_session(args,model=None)
    def move_child(target_tag):
        rows=c286.ocr_rows_band(s,550,720,x0=0,x1x=430,scale=3)
        cubes=[y for y,txt in rows if 'cube' in txt.lower()]
        print(f"{LOG} rows={rows} cubes={cubes}")
        from harness import winutil
        winutil.real_click_screen(60,cubes[0]); time.sleep(1.0)
        cur,boxes=c283.read_position(s); print(f"{LOG} child cur={cur} boxes={boxes}")
        return cur, rows
    def op_moved(op,tabx,left_center,right_center):
        import m7_common as m7
        bx,_=m7.find_slot(s,lambda x:"mesh boolean" in x); print(f"{LOG} {op} slot={bx}")
        from harness import winutil
        m7.click_slot(s,bx); time.sleep(1.5)
        t.hold_click(tabx,135)
        t.hold_click(*t.PART1_SEL)
        lx=int(round(1170+(left_center-135)*1.867)); rx=int(round(1170+(right_center-135)*1.867))
        t.hold_click(lx,527,f"{op}_L@{lx}")
        t.hold_click(*t.PART2_SEL)
        t.hold_click(rx,527,f"{op}_R@{rx}")
        words=t.panel_words(s); print(f"{LOG} {op} words={words}")
        cands=[q for q in words if q[2]>195 and (op[:4] in q[0].lower() or q[3]>40)]
        pick=max(cands,key=lambda q:q[2]) if cands else None
        print(f"{LOG} {op} pick={pick}")
        if pick: t.hold_click(pick[1]+pick[3]//2,pick[2]+pick[4]//2,f"{op}_res",post=0.5); time.sleep(3.0)
        print(f"{LOG} {op} info={t.info_fields(s)}")
        print(f"{LOG} {op} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
    try:
        m7=None
        print(f"{LOG} setup={t.setup_two_cubes(s)}")
        print(f"{LOG} subdiv={t.subdivide_left_cube(s)['ok']}")
        ok,lab,rows=t.assemble(s); print(f"{LOG} assemble={ok} info={t.info_fields(s)}")
        cur,rows=move_child("m1")
        target1=130 if (cur is not None and cur<145) else 155
        print(f"{LOG} move1 target={target1} -> {c283.move_x(s,target1)}")
        print(f"{LOG} after move1 info={t.info_fields(s)}")
        # intersection moved (target1, other stays 150 if target1=130 or 135 if155)
        left1,right1=(min(target1,150 if target1<145 else 135),max(target1,150 if target1<145 else 135))
        # determine other center: child cur was original; sum centers=285
        other=285-cur if cur is not None else (150 if target1==130 else 135)
        left1,right1=min(target1,other),max(target1,other)
        op_moved("intersection",1438,left1,right1)
        if t.panel_visible(s): t.press_key(0x1B); time.sleep(0.5)
        t.undo(s)
        print(f"{LOG} after undo info={t.info_fields(s)} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
        # move further for difference
        cur2,rows2=move_child("m2")
        target2=cur2-5 if cur2 is not None else 125
        print(f"{LOG} move2 cur={cur2} target={target2} -> {c283.move_x(s,target2)}")
        print(f"{LOG} after move2 info={t.info_fields(s)}")
        other2=other
        # after undo, selected child should still target1; moving to target2; other unchanged
        left2,right2=min(target2,other2),max(target2,other2)
        op_moved("difference",1363,left2,right2)
        print(f"{LOG} alive={s.alive()}")
    finally:
        s.close(); print(f"{LOG} closed")
    return 0
if __name__=="__main__": raise SystemExit(main())
