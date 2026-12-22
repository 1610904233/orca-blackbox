#!/usr/bin/env python3
# probe_295_calib2.py — select Fuzzy skin "Contour" (fuzzy_skin=external),
# set point_distance=0.6 / thickness=0.3, slice, compare against g0.
import math, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p295b]"
KEYS=("fuzzy_skin","fuzzy_skin_point_distance","fuzzy_skin_thickness",
      "fuzzy_skin_mode","fuzzy_skin_noise_type","fuzzy_skin_scale",
      "fuzzy_skin_octaves","fuzzy_skin_persistence","fuzzy_skin_first_layer")

def analyze(path):
    txt=path.read_text(errors="replace")
    echo={}
    for k in KEYS:
        m=re.search(rf"; {k} = ([^\n]+)",txt)
        if m: echo[k]=m.group(1).strip()
    layer=-1; cur=None; x=y=None
    type_len=Counter(); type_moves=Counter()
    outer={}
    bbox=[1e9,-1e9,1e9,-1e9]
    layers=0
    for raw in txt.splitlines():
        s=raw.strip()
        if s==";LAYER_CHANGE":
            layer+=1; layers+=1; continue
        if s.startswith(";TYPE:"):
            cur=s[6:].strip(); continue
        if not s.startswith(("G0 ","G1 ")): continue
        mx=re.search(r"\bX(-?[0-9.]+)",s); my=re.search(r"\bY(-?[0-9.]+)",s); me=re.search(r"\bE(-?[0-9.]+)",s)
        nx=float(mx.group(1)) if mx else x; ny=float(my.group(1)) if my else y
        e=float(me.group(1)) if me else None
        if e is not None and e>0 and nx is not None and ny is not None:
            l=math.hypot(nx-x,ny-y) if x is not None else 0.0
            type_len[cur]+=l; type_moves[cur]+=1
            if cur=="Outer wall":
                outer.setdefault(layer,[]).append((x,y,nx,ny,l))
            if cur and cur!="Custom":
                bbox[0]=min(bbox[0],nx);bbox[1]=max(bbox[1],nx)
                bbox[2]=min(bbox[2],ny);bbox[3]=max(bbox[3],ny)
        x,y=nx,ny
    return dict(echo=echo,layers=layers,type_len=dict(type_len),
                type_moves=dict(type_moves),outer=outer,bbox=bbox)

def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    g0=out_dir/"probe295_g0.gcode"; g2=out_dir/"probe295_g2.gcode"
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_sphere=True")
        import probe_295_calib as c295
        print(f"{LOG} add={c295.add_sphere(session)}")
        c238.switch_to_prepare(session); time.sleep(1.5)
        c286.click_scope(session,'Global'); time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        pp.click_tab(session,'Others','skirt',timeout_s=20.0); time.sleep(1.0)
        pp.neutralize_focus(session)
        # open fuzzy skin combo
        y,txt=c290.find_row(session, lambda t:"fuzzy skin ~" in t, max_down=30)
        print(f"{LOG} fuzzy row y={y} txt={txt!r}")
        rc=c290.row_controls(session,y)
        cands=[c for c in rc if c["cls"]=="wxWindowNR" and len(c["text"].strip())>0 and c["w"]>=80]
        ctl=cands[0]; before=ctl["text"].strip()
        c290.click_rect(ctl["rect"]); time.sleep(0.8)
        pops=[(cl,ti,re_,hw) for cl,ti,re_,hw in mixing_util.toplevel(session.pid) if cl=="wxWindowNR" and ti=="panel"]
        print(f"{LOG} pops={pops}")
        if pops:
            pr=pops[-1][2]
            import cv2, numpy as np
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            crop=img[pr[1]:pr[3],pr[0]:pr[2]]
            cv2.imwrite(str(out_dir/"probe295_fuzzy_popup.png"),crop)
            ws=mdu.ocr_words_img(crop,scale=3,psm=6)
            print(f"{LOG} popup size={(pr[2]-pr[0],pr[3]-pr[1])} words={ws}")
            hit=next((w for w in ws if "contour" in w[0].lower()),None)
            if hit:
                _t,xw,yw,ww,hh=hit
                c290.click_rect((pr[0]+xw,pr[1]+yw,pr[0]+xw+ww,pr[1]+yw+hh))
                time.sleep(1.0)
                print(f"{LOG} clicked contour")
            else:
                print(f"{LOG} no contour word")
        rc2=c290.row_controls(session,y)
        print(f"{LOG} after controls={[(c['text'],c['cls']) for c in rc2]}")
        ok_pd,old_pd,new_pd,_=c290.set_float_checked(session,lambda t:"fuzzy skin point distance" in t,"0.6","pd")
        ok_th,old_th,new_th,_=c290.set_float_checked(session,lambda t:"fuzzy skin thickness" in t,"0.3","th")
        print(f"{LOG} pd={ok_pd} {old_pd}->{new_pd} th={ok_th} {old_th}->{new_th}")
        print(f"{LOG} combo slice={c290.slice_export(session,g2,'combo')}")
        b0=analyze(g0) if g0.exists() else None
        b2=analyze(g2) if g2.exists() else None
        if not (b0 and b2):
            print(f"{LOG} missing gcode g0={g0.exists()} g2={g2.exists()}"); return 0
        print(f"{LOG} g0 echo={b0['echo']} layers={b0['layers']} moves={sum(b0['type_moves'].values())} bbox={b0['bbox']}")
        print(f"{LOG} g2 echo={b2['echo']} layers={b2['layers']} moves={sum(b2['type_moves'].values())} bbox={b2['bbox']}")
        print(f"{LOG} g0 type_len={ {k:round(v,1) for k,v in sorted(b0['type_len'].items())} }")
        print(f"{LOG} g2 type_len={ {k:round(v,1) for k,v in sorted(b2['type_len'].items())} }")
        print(f"{LOG} g0 type_moves={dict(b0['type_moves'])}")
        print(f"{LOG} g2 type_moves={dict(b2['type_moves'])}")
        # outer geometry
        cx=cy=None
        allpts=[(x0,y0) for l in b0["outer"].values() for x0,y0,x1,y1,ll in l]
        if allpts:
            cx=(min(p[0] for p in allpts)+max(p[0] for p in allpts))/2
            cy=(min(p[1] for p in allpts)+max(p[1] for p in allpts))/2
        print(f"{LOG} center=({cx},{cy})")
        devs=[]; segs_f=[]; segs_b=[]
        layer_stats=[]
        for l in sorted(b0["outer"]):
            bp=b0["outer"][l]
            fp=b2["outer"].get(l,[])
            br=[math.hypot(x0-cx,y0-cy) for x0,y0,x1,y1,ll in bp if x0 is not None]
            fr=[math.hypot(x0-cx,y0-cy) for x0,y0,x1,y1,ll in fp if x0 is not None]
            if br:
                rnom=sorted(br)[len(br)//2]
            else: rnom=0
            if fr:
                devs.extend(r-rnom for r in fr)
            segs_b.extend(ll for *_,ll in bp if ll>0)
            segs_f.extend(ll for *_,ll in fp if ll>0)
            if l in (0,7,20,50,100,130) and fr:
                layer_stats.append((l,len(bp),len(fp),round(rnom,3),
                                    round(min(fr)-rnom,3),round(max(fr)-rnom,3)))
        print(f"{LOG} layer stats (l,n_b,n_f,rnom,min_dev,max_dev)={layer_stats}")
        if devs:
            ds=sorted(devs)
            print(f"{LOG} combo rdev n={len(ds)} min={ds[0]:.3f} p1={ds[int(len(ds)*.01)]:.3f} "
                  f"p10={ds[int(len(ds)*.1)]:.3f} p50={ds[len(ds)//2]:.3f} "
                  f"p90={ds[int(len(ds)*.9)]:.3f} p99={ds[int(len(ds)*.99)]:.3f} max={ds[-1]:.3f}")
        if segs_b and segs_f:
            sb=sorted(segs_b); sf=sorted(segs_f)
            print(f"{LOG} outer segs baseline n={len(sb)} p10={sb[int(len(sb)*.1)]:.3f} p50={sb[len(sb)//2]:.3f} p90={sb[int(len(sb)*.9)]:.3f}")
            print(f"{LOG} outer segs fuzzy n={len(sf)} p10={sf[int(len(sf)*.1)]:.3f} p50={sf[len(sf)//2]:.3f} p90={sf[int(len(sf)*.9)]:.3f}")
        # diffs non-outer
        diffs={}
        for k in set(b0["type_len"])|set(b2["type_len"]):
            if k=="Outer wall": continue
            v0=b0["type_len"].get(k,0); v1=b2["type_len"].get(k,0)
            if abs(v0-v1)>0.05 or b0["type_moves"].get(k,0)!=b2["type_moves"].get(k,0):
                diffs[k]=(round(v0,2),round(v1,2),b0["type_moves"].get(k,0),b2["type_moves"].get(k,0))
        print(f"{LOG} non-outer diffs={diffs}")
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
