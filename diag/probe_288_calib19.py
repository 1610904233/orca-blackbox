#!/usr/bin/env python3
# probe_288_calib19.py — inspect Material settings dialog rows for
# cadence/bias/gradient/mixed options.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288s]"


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    from harness import mix_dialog_util as mdu, import_util
    import material_settings_util as msu
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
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
        md = msu.open_dialog(session)
        print(f"{LOG} matdlg={hex(md) if md else None}")
        if md:
            words = msu.capture_words(md)
            rows = msu.rows_of(words)
            print(f"{LOG} initial rows={rows}")
            import ctypes
            from harness import winutil
            # wheel dialog a bunch and print all unique rows
            seen = []
            for i in range(15):
                rows = msu.rows_of(msu.capture_words(md))
                for y, t in rows:
                    if t not in seen:
                        seen.append(t)
                if any(k in " ".join(seen).lower() for k in
                       ("dither", "cadence", "bias", "gradient", "mixed")):
                    print(f"{LOG} HIT at step {i}: {seen}")
                winutil.user32.SetCursorPos(900, 500)
                time.sleep(0.1)
                winutil.user32.mouse_event(0x0800, 0, 0, -360, 0)
                time.sleep(0.5)
            print(f"{LOG} all rows={seen}")
            winutil.close_window(md)
            time.sleep(1.0)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
