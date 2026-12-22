#!/usr/bin/env python3
# probe_294_calib.py — #294 timelapse_type=2 + slicing_mode=regular:
# baseline Benchy, find UI rows/options, combo slice/export, compare G-code.
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p294]"


def analyze_gcode(path, tag):
    txt = path.read_text(errors="replace")
    echo = {}
    for m in re.finditer(r"^; ([A-Za-z0-9_]+) = (.*)$", txt, re.M):
        k, v = m.group(1), m.group(2).strip()
        if k not in echo:
            echo[k] = v
    keys = ("timelapse_type", "slicing_mode", "layer_height",
            "print_settings_id", "filament_type", "spiral_mode",
            "enable_timelapse", "timelapse_type", "different_settings_to_system")
    print(f"{LOG} {tag} echo="
          f"{ {k: echo.get(k) for k in dict.fromkeys(keys)} } "
          f"size={path.stat().st_size}")
    lines = txt.splitlines()
    # all keys containing timelapse/slicing
    rel = {k: v for k, v in echo.items()
           if "timelapse" in k.lower() or "slicing" in k.lower()}
    print(f"{LOG} {tag} rel_echo={rel}")
    # G-code commands/comments related to timelapse/park
    markers = Counter()
    samples = []
    layer = -1
    layers = {}
    cur_type = None
    x = y = None
    ext_cache = []
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        low = s.lower()
        if any(q in low for q in ("timelapse", "park", "photo", "frame")):
            markers[s[:120]] += 1
            if len(samples) < 25 and s[:120] not in samples:
                samples.append(s[:120])
        if s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            mx = re.search(r"\bX(-?[0-9.]+)", s)
            my = re.search(r"\bY(-?[0-9.]+)", s)
            me = re.search(r"\bE(-?[0-9.]+)", s)
            nx = float(mx.group(1)) if mx else x
            ny = float(my.group(1)) if my else y
            e = float(me.group(1)) if me else None
            if e is not None and e > 0 and nx is not None and ny is not None:
                layers.setdefault(layer, []).append((cur_type, round(nx, 3), round(ny, 3), round(e, 5)))
            x, y = nx, ny
    print(f"{LOG} {tag} layers={layer+1} ext_moves="
          f"{sum(len(v) for v in layers.values())} "
          f"types={Counter(t for v in layers.values() for t, *_ in v)}")
    print(f"{LOG} {tag} marker_counts={markers.most_common(20)}")
    print(f"{LOG} {tag} marker_samples={samples[:20]}")
    # sample around first TIMELAPSE_TAKE_FRAME
    for i, ln in enumerate(lines):
        if "TIMELAPSE_TAKE_FRAME" in ln.upper():
            print(f"{LOG} {tag} ctx around marker @{i}: " +
                  " | ".join(x.strip()[:65] for x in lines[max(0, i - 6):i + 10]))
            break
    return echo, layers, markers


def dump_others_rows(session):
    from harness import process_panel as pp, winutil
    import m8x_290_skirt_draft_shield_combo as c290
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    seen = []
    for step in range(18):
        rows = c290.rows_now(session)
        for y, t in rows:
            if (y, t) not in seen:
                seen.append((y, t))
        if any("timelapse" in t.lower() or "time lapse" in t.lower()
               for y, t in rows):
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    print(f"{LOG} others rows unique({len(seen)}):")
    for y, t in seen:
        print(f"{LOG}   {y}: {t!r}")
    return seen


def select_row_enum(session, matcher, target_word, tag):
    from harness import process_panel as pp, mixing_util, winutil, mix_dialog_util as mdu
    import m8x_290_skirt_draft_shield_combo as c290
    import cv2
    import numpy as np
    y, txt = c290.find_row(session, matcher, max_down=25)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, txt
    rc = c290.row_controls(session, y)
    print(f"{LOG} {tag} controls="
          f"{[(c['text'], c['cls'], c['rect']) for c in rc]}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        return False, None, txt
    ctl = cands[0]
    before = ctl["text"].strip()
    print(f"{LOG} {tag} before={before!r}")
    if target_word and target_word.lower() in before.lower():
        return True, before, txt
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} {tag} pops={pops}")
    if not pops:
        return False, before, txt
    pr = pops[-1][2]
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
    print(f"{LOG} {tag} popup size={(pr[2]-pr[0],pr[3]-pr[1])} words={ws}")
    hit = None
    if target_word:
        hit = next((w for w in ws if target_word.lower() in w[0].lower()), None)
    if hit:
        t, xw, yw, ww, hh = hit
        c290.click_rect((pr[0] + xw, pr[1] + yw,
                         pr[0] + xw + ww, pr[1] + yw + hh))
        time.sleep(1.0)
        print(f"{LOG} {tag} clicked {t!r}")
    y2, txt2 = c290.find_row(session, matcher, max_down=25, reset=False)
    rc2 = c290.row_controls(session, y2) if y2 is not None else []
    print(f"{LOG} {tag} after row y={y2} txt={txt2!r} "
          f"controls={[(c['text'], c['cls']) for c in rc2]}")
    return bool(hit), before, txt2


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe294_g0.gcode"
    g1 = out_dir / "probe294_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c290.add_benchy(session)}")
        time.sleep(1.0)
        print(f"{LOG} baseline slice={c290.slice_export(session, g0, 'baseline')} "
              f"size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists() and g0.stat().st_size > 0:
            analyze_gcode(g0, "baseline")

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        dump_others_rows(session)
        # slicing mode default / enum
        print(f"{LOG} slicing mode row check")
        select_row_enum(session, lambda t: "slicing mode" in t, None, "slicing")
        # timelapse
        print(f"{LOG} timelapse row check")
        select_row_enum(session, lambda t: "timelapse" in t or "time lapse" in t,
                        None, "timelapse")

        # slice combo with current (may need select after seeing popup)
        print(f"{LOG} combo slice={c290.slice_export(session, g1, 'combo')} "
              f"size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists() and g1.stat().st_size > 0:
            analyze_gcode(g1, "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
