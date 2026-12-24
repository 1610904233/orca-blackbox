#!/usr/bin/env python3
# m8x_304_version_upgrade_user_preset.py — 飞书基线 #304（冒烟, P0）
# feishu: baseline#304
# 行文: 前置条件：在旧版本（例如 2.4.2）和当前新版本；
#       1.在旧版本中创建自定义用户预设
#       2.关闭旧版本，打开新版本，观察耗材列表中用户预设情况
# 预期:
#       1、新版本中用户预设未丢失
#
# 实测口径（12-24，旧包 orca242_latest = 2.4.2，新包 orca250_1220_94d7c44）：
#   - 共享同一 datadir（artifacts/m8x_304_upgrade_profile），使用同一混合夹具
#     mixed_filament_test.3mf，三类自定义用户预设分别创建/验证：
#     (1) 耗材预设：旧版 slot1（Generic PETG）槽位行小按钮 → #32768 菜单首行
#         Edit → 'Material settings' → Softening temperature 70→80 → 顶部
#         软盘图标 (~1184,272) → 'Save preset'（正文 'Save Filament as'）→
#         名称 Edit 改 Z304USERFIL → 'User Preset' → OK；落盘
#         user/default/filament/Z304USERFIL.json（from=User, inherits=Generic
#         PETG @U1 0.8 nozzle, temperature_vitrification=80）+ .info；
#         旧版 slot1 组合框显示 'Z304USERFIL'；
#     (2) 工艺预设：旧版 Quality 页 Layer height 0.4→0.3（dirty）→ Process
#         预设行首个图标（tooltip 'Save current Process'）→ 'Save preset'
#         （正文 'Save Process as'）→ Z304PROCESS + User Preset + OK；
#         落盘 user/default/process/Z304PROCESS.json（from=User,
#         inherits=0.40mm Standard @Snapmaker U1 (0.8 nozzle),
#         layer_height=0.3, print_settings_id=Z304PROCESS）+ .info；
#         旧版工艺组合框显示 'Z304PROCESS'；
#     (3) 机器预设：旧版 Printer 行铅笔 (~383,158) → #32770 'Printer
#         settings' → 顶部软盘图标 (~1184,272) → 'Save preset'（正文
#         'Save Machine as'）→ Z304MACHINE + User Preset + OK → Cancel 关
#         对话框；落盘 user/default/machine/Z304MACHINE.json（from=User,
#         inherits=Snapmaker U1 (0.8 nozzle), printer_settings_id=Z304MACHINE）
#         + .info；
#   - 关闭旧版本后，用同一 datadir（fresh=False，不重新 seed）启动新版 2.5.0：
#       * 三个 json/.info 仍在且内容一致；耗材/工艺/机器三个列表 UI 均可检索到
#         自定义预设——耗材：slot1 选择框左栏 '------ User presets ------'
#         → hover 'Custom' 右栏 OCR 命中 Z304USERFIL；工艺：点击 Process 组合框
#         (34,644)-(357,670) 弹出面板 OCR 命中 'User presets' + Z304PROCESS；
#         机器：点击 Printer 区 (5,124)-(417,192) 中心弹出面板 OCR 命中
#         'User presets' + Z304MACHINE。
#   - 2.4.2/2.5.0 的保存对话框标题均为 'Save preset'（正文才是 Save Xxx as），
#     名称框为原生 Edit，'User Preset'/'OK' 是 wxWindowNR（按文本点）。
#   - 2.5.0 耗材选择框左/右栏是独立 wxWindowNR 'panel' 顶层窗口，左栏分组需
#     hover 才切换右栏（与 PITFALLS 21.3 的 2.4.1 行为一致）；工艺/机器下拉
#     点击即弹出单栏 panel，用户预设分区在顶部可直接 OCR。
#
# 录像: artifacts/shots/m8x_304_version_upgrade_user_preset_old242/m8x_304_version_upgrade_user_preset_old242_run.mp4
#       artifacts/shots/m8x_304_version_upgrade_user_preset_new250/m8x_304_version_upgrade_user_preset_new250_run.mp4
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x304]"
OLD_EXE = Path(os.environ.get("ORCA_BB_OLD_EXE", r"C:\coil\apps\orca242_latest\Snapmaker_Orca\snapmaker-orca.exe"))
FIL_NAME = "Z304USERFIL"
PROC_NAME = "Z304PROCESS"
MACH_NAME = "Z304MACHINE"
EXP_FIL_INHERITS = "Generic PETG @U1 0.8 nozzle"
EXP_PROC_INHERITS = "0.40mm Standard @Snapmaker U1 (0.8 nozzle)"
EXP_MACH_INHERITS = "Snapmaker U1 (0.8 nozzle)"


def patch_archiver(tag):
    from harness import shot_archive
    if not hasattr(shot_archive, "_orig_start_archiver"):
        shot_archive._orig_start_archiver = shot_archive.start_archiver
    orig = shot_archive._orig_start_archiver

    def named(session, name, interval=3.0, out_root=None):
        return orig(session, f"{name}_{tag}", interval=interval, out_root=out_root)
    shot_archive.start_archiver = named


def child_exact(children, text):
    for t, r, h in children:
        if t.strip() == text:
            return r, h
    return None, None


def main() -> int:
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8_common as m8
    import m5g_preset_manage as m5g
    import m8x_123_softening_temp as c123
    from harness import launcher, winutil, export_util, mix_dialog_util as mdu
    from harness import process_panel as pp
    from m3_common import MIXED_3MF, boot_session, add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    out_dir = Path(args.datadir).parent
    datadir = out_dir / "m8x_304_upgrade_profile"
    args.datadir = datadir
    new_exe = Path(args.exe) if args.exe else Path(launcher.default_exe())
    fil_json = datadir / "user" / "default" / "filament" / f"{FIL_NAME}.json"
    fil_info = datadir / "user" / "default" / "filament" / f"{FIL_NAME}.info"
    proc_json = datadir / "user" / "default" / "process" / f"{PROC_NAME}.json"
    proc_info = datadir / "user" / "default" / "process" / f"{PROC_NAME}.info"
    mach_json = datadir / "user" / "default" / "machine" / f"{MACH_NAME}.json"
    mach_info = datadir / "user" / "default" / "machine" / f"{MACH_NAME}.info"
    results = {}

    def shot(name=None):
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4), cv2.COLOR_BGRA2BGR)
        if name:
            cv2.imwrite(str(out_dir / name), img)
        return img

    def click(x, y, hold=80, wait=0.8):
        winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
        winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)

    def pid_windows(session, skip=()):
        out = []
        for h, p in winutil.enum_windows():
            if p != session.pid or h in skip:
                continue
            out.append((h, winutil.window_class(h), winutil.window_title(h),
                        winutil.window_rect(h)))
        return out

    def wait_new_dialog(session, skip=(), timeout=4.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for h, cls, title, rect in pid_windows(session, skip):
                if cls == "#32770":
                    return (cls, title, rect, h)
            time.sleep(0.25)
        return None

    def save_dialog_fill(session, cand, name):
        """Fill name Edit + User Preset + OK in a 'Save preset' dialog."""
        print(f"{LOG} save dialog title={cand[1]!r} rect={cand[2]}")
        ch = export_util._children_texts(cand[3])
        er, eh = None, None
        for t2, r2, h2 in ch:
            if winutil.window_class(h2) == "Edit" and winutil.user32.IsWindowVisible(h2):
                er, eh = r2, h2
                break
        name_ok = False
        if eh:
            winutil.force_set_foreground(cand[3]); time.sleep(0.3)
            click((er[0] + er[2]) // 2, (er[1] + er[3]) // 2, 80, 0.4)
            mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
            time.sleep(0.15)
            mdu._send_keys([(0x2E, False), (0x2E, True)])
            time.sleep(0.2)
            mdu._send_chars(name)
            time.sleep(0.4)
            txt = winutil.edit_text(eh)
            print(f"{LOG} name box after typing={txt!r}")
            name_ok = txt.strip() == name
        rr, _rh = child_exact(ch, "User Preset")
        print(f"{LOG} User Preset radio={rr}")
        if rr:
            click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 0.5)
        okr, _okh = child_exact(ch, "OK")
        print(f"{LOG} OK={okr}")
        if okr:
            click((okr[0] + okr[2]) // 2, (okr[1] + okr[3]) // 2, 80, 3.0)
        closed = not bool(winutil.user32.IsWindowVisible(cand[3]))
        return bool(name_ok and closed)

    def read_json(path):
        try:
            return json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except Exception:                                           # noqa: BLE001
            return {}

    def ocr_tokens(img):
        ws = mdu.ocr_words_img(img, scale=2, psm=6)
        return [w[0] for w in ws], ws

    def popup_panels(session):
        return [w for w in pid_windows(session)
                if w[1] == "wxWindowNR" and (w[2] or "").lower() == "panel"]

    def close_popups(session, combo_rect=None):
        # process/machine lists close on ESC; the two-column filament picker
        # only closes when its combo is clicked again (probe_304_close).
        for _ in range(2):
            if not popup_panels(session):
                break
            winutil.force_set_foreground(session.hwnd); time.sleep(0.2)
            winutil.user32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.08)
            winutil.user32.keybd_event(0x1B, 0, 2, 0); time.sleep(0.5)
        if popup_panels(session) and combo_rect:
            click((combo_rect[0] + combo_rect[2]) // 2,
                  (combo_rect[1] + combo_rect[3]) // 2, 100, 0.9)
        ok = not popup_panels(session)
        print(f"{LOG} popups closed={ok} remaining={[(w[1], w[2], w[3]) for w in popup_panels(session)]}")
        return ok

    # ===================== s1: old 2.4.2 creates 3 user presets =====================
    results["前置：旧版本 2.4.2 包存在"] = (
        "PASS" if OLD_EXE.exists() else f"FAIL (missing {OLD_EXE})")
    if not OLD_EXE.exists():
        return m7.m7_verdict(results)
    patch_archiver("old242")
    args.exe = str(OLD_EXE)
    session = boot_session(args, model=MIXED_3MF, fresh=True)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok_arr, frac = m8.wait_arrival(session)
        print(f"{LOG} [old] arrival={ok_arr} frac={frac:.3f}")
        results["旧版本2.4.2启动并加载混合夹具"] = (
            f"PASS (arrival={ok_arr}, frac={frac:.3f})" if ok_arr else
            f"FAIL (arrival={ok_arr}, frac={frac:.3f})")
        if not ok_arr:
            return m7.m7_verdict(results)
        shot("m8x_304_old_main.png")

        # ---------- (1) filament preset ----------
        dlg = None
        slots = m8.wait_slots(session)
        print(f"{LOG} [old] slots={[(s['slot'], (s['combo'][0] if s.get('combo') else None)) for s in slots]}")
        hit = next((s for s in slots if s["slot"] == 1), None)
        if hit and hit.get("picker"):
            r = hit["picker"]
            click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, 100, 1.2)
            menu = export_util.wait_toplevel(
                session.pid, lambda c, t, r2: c == "#32768", timeout_s=2.5)
            if menu:
                mr = menu[2]
                click(mr[0] + 20, mr[1] + 12, 80, 1.5)
                dlg = export_util.wait_toplevel(
                    session.pid,
                    lambda c, t, r2: c == "#32770" and "material" in (t or "").lower(),
                    timeout_s=6.0)
            else:
                m7.dismiss_menus(session)
        print(f"{LOG} [old] material dialog={dlg}")
        if dlg:
            shot("m8x_304_old_editor.png")
            lab, box = c123.softening_box(dlg)
            before = c123.read_field(dlg, lab) if lab else None
            changed = False
            if before and box:
                c123.type_into(before[0], before[1], "80")
                after = c123.read_field(dlg, lab)
                print(f"{LOG} [old] softening={before[2]}->{after[2] if after else None}")
                changed = bool(after and after[2].strip() == "80")
            kids = export_util._children_texts(dlg[3])
            icons = [(r, h) for t, r, h in kids
                     if winutil.window_class(h) == "Button"
                     and (r[2] - r[0]) in range(14, 20) and (r[3] - r[1]) in range(24, 30)
                     and r[1] < dlg[2][1] + 90]
            icons.sort(key=lambda c: (abs(((c[0][0] + c[0][2]) // 2) - 1184), -c[0][0]))
            save_cand = None
            for r, h in icons:
                click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, 80, 1.8)
                save_cand = wait_new_dialog(session, skip=(session.hwnd, dlg[3]))
                if save_cand:
                    break
            print(f"{LOG} [old] filament save dialog={save_cand}")
            fil_saved = False
            if save_cand:
                shot("m8x_304_old_fil_save_dialog.png")
                fil_saved = save_dialog_fill(session, save_cand, FIL_NAME)
            c123.close_editor(dlg)
            time.sleep(1.0)
            print(f"{LOG} [old] editor closed={not bool(winutil.user32.IsWindowVisible(dlg[3]))}")
            fdata = read_json(fil_json)
            fvit = fdata.get("temperature_vitrification")
            fil_ok = bool(
                fil_saved and changed and fil_json.exists() and fil_info.exists()
                and fdata.get("name") == FIL_NAME and fdata.get("from") == "User"
                and fdata.get("inherits") == EXP_FIL_INHERITS
                and isinstance(fvit, list) and fvit and str(fvit[0]) == "80")
            slots2 = m8.wait_slots(session)
            combo1 = next((s["combo"][0] for s in slots2 if s["slot"] == 1 and s.get("combo")), "")
            results["旧版本保存用户耗材预设 Z304USERFIL（软化温度70→80 + Save Filament as→User Preset）"] = (
                f"PASS (changed={changed}, saved={fil_saved}, json={fil_json.name} "
                f"{fil_json.stat().st_size if fil_json.exists() else 0}B, "
                f"inherits={fdata.get('inherits')!r}, vitr={fvit}, slot1={combo1!r})"
                if fil_ok and combo1 == FIL_NAME else
                f"FAIL (changed={changed}, saved={fil_saved}, json={fil_json.exists()}, "
                f"info={fil_info.exists()}, data={fdata}, slot1={combo1!r})")
        else:
            results["旧版本保存用户耗材预设 Z304USERFIL（软化温度70→80 + Save Filament as→User Preset）"] = "FAIL (Material settings dialog not opened)"
        shot("m8x_304_old_after_filament.png")

        # ---------- (2) process preset ----------
        try:
            pp.ensure_advanced(session, want=True)
            tab_ok = pp.click_tab(session, "Quality", "height")
            hitf = pp.wait_float_edit(session)
            print(f"{LOG} [old] Quality tab={tab_ok} layer hit={hitf}")
            dirty = False
            if hitf:
                r, h, old = hitf
                new = pp.real_edit_set(session, r, h, "0.3")
                pp.neutralize_focus(session)
                dirty = bool(new and new.startswith("0.3"))
                print(f"{LOG} [old] layer height {old}->{new}")
            time.sleep(1.5)
            btns = m5g.preset_row_buttons(session)
            print(f"{LOG} [old] process row buttons={btns}")
            save_cand = None
            # leftmost preset-row icon = save floppy (tooltip 'Save current Process'
            # verified by probe_304_extra); fallback to tooltip search.
            for rr, hh in btns[:2]:
                click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 1.8)
                save_cand = wait_new_dialog(session, skip=(session.hwnd,))
                if save_cand:
                    break
            if not save_cand:
                r2, h2, tip = m5g.find_button_by_tooltip(session, "save")
                print(f"{LOG} [old] save via tooltip={r2} tip={tip!r}")
                if r2:
                    click((r2[0] + r2[2]) // 2, (r2[1] + r2[3]) // 2, 80, 1.8)
                    save_cand = wait_new_dialog(session, skip=(session.hwnd,))
            print(f"{LOG} [old] process save dialog={save_cand}")
            if save_cand:
                shot("m8x_304_old_proc_save_dialog.png")
                saved = save_dialog_fill(session, save_cand, PROC_NAME)
                pdata = read_json(proc_json)
                proc_ok = bool(
                    dirty and saved and proc_json.exists() and proc_info.exists()
                    and pdata.get("name") == PROC_NAME and pdata.get("from") == "User"
                    and pdata.get("inherits") == EXP_PROC_INHERITS
                    and pdata.get("layer_height") == "0.3"
                    and pdata.get("print_settings_id") == PROC_NAME)
                pcombo = m5g.preset_row_text(session)
                results["旧版本保存用户工艺预设 Z304PROCESS（层高0.4→0.3 + Save current Process）"] = (
                    f"PASS (dirty={dirty}, saved={saved}, json={proc_json.name} "
                    f"{proc_json.stat().st_size if proc_json.exists() else 0}B, "
                    f"inherits={pdata.get('inherits')!r}, layer_height={pdata.get('layer_height')!r}, "
                    f"combo={pcombo!r})"
                    if proc_ok and pcombo == PROC_NAME else
                    f"FAIL (dirty={dirty}, saved={saved}, json={proc_json.exists()}, "
                    f"data={pdata}, combo={pcombo!r})")
            else:
                results["旧版本保存用户工艺预设 Z304PROCESS（层高0.4→0.3 + Save current Process）"] = "FAIL (save dialog not opened)"
        except Exception as exc:                                    # noqa: BLE001
            print(f"{LOG} [old] process step exc={exc!r}")
            results["旧版本保存用户工艺预设 Z304PROCESS（层高0.4→0.3 + Save current Process）"] = f"FAIL (exc={exc!r})"
        shot("m8x_304_old_after_process.png")

        # ---------- (3) machine preset ----------
        click(383, 158, 100, 1.8)
        pd = export_util.wait_toplevel(
            session.pid, lambda c, t, r2: c == "#32770" and "printer" in (t or "").lower(),
            timeout_s=5.0)
        print(f"{LOG} [old] printer settings dlg={pd}")
        shot("m8x_304_old_printer_dlg.png")
        if pd:
            kids = export_util._children_texts(pd[3])
            icons = [(r, h) for t, r, h in kids
                     if winutil.window_class(h) == "Button"
                     and (r[2] - r[0]) in range(14, 20) and (r[3] - r[1]) in range(24, 30)
                     and r[1] < pd[2][1] + 110]
            icons.sort(key=lambda c: (abs(((c[0][0] + c[0][2]) // 2) - 1184), -c[0][0]))
            print(f"{LOG} [old] printer dlg icons={icons[:4]}")
            save_cand = None
            for rr, hh in icons[:3]:
                click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 1.8)
                save_cand = wait_new_dialog(session, skip=(session.hwnd, pd[3]))
                if save_cand:
                    break
            print(f"{LOG} [old] machine save dialog={save_cand}")
            saved = False
            if save_cand:
                shot("m8x_304_old_mach_save_dialog.png")
                saved = save_dialog_fill(session, save_cand, MACH_NAME)
            cr, _ch = child_exact(export_util._children_texts(pd[3]), "Cancel")
            if cr:
                click((cr[0] + cr[2]) // 2, (cr[1] + cr[3]) // 2, 80, 1.2)
            else:
                winutil.close_window(pd[3]); time.sleep(1.0)
            print(f"{LOG} [old] printer dlg closed={not bool(winutil.user32.IsWindowVisible(pd[3]))}")
            mdata = read_json(mach_json)
            mach_ok = bool(
                saved and mach_json.exists() and mach_info.exists()
                and mdata.get("name") == MACH_NAME and mdata.get("from") == "User"
                and mdata.get("inherits") == EXP_MACH_INHERITS
                and mdata.get("printer_settings_id") == MACH_NAME)
            results["旧版本保存用户机器预设 Z304MACHINE（Printer settings → Save Machine as→User Preset）"] = (
                f"PASS (saved={saved}, json={mach_json.name} "
                f"{mach_json.stat().st_size if mach_json.exists() else 0}B, "
                f"inherits={mdata.get('inherits')!r}, "
                f"printer_settings_id={mdata.get('printer_settings_id')!r})"
                if mach_ok else
                f"FAIL (saved={saved}, json={mach_json.exists()}, info={mach_info.exists()}, "
                f"data={mdata})")
        else:
            results["旧版本保存用户机器预设 Z304MACHINE（Printer settings → Save Machine as→User Preset）"] = "FAIL (Printer settings dialog not opened)"
        shot("m8x_304_old_after_machine.png")
    finally:
        session.close()
        print(f"{LOG} [old] session closed")
    time.sleep(3.0)

    # ===================== s2: new 2.5.0 reads same datadir =====================
    patch_archiver("new250")
    args.exe = str(new_exe)
    session = boot_session(args, model=MIXED_3MF, fresh=False)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok_arr, frac = m8.wait_arrival(session)
        print(f"{LOG} [new] arrival={ok_arr} frac={frac:.3f}")
        results["新版本2.5.0使用同一数据目录启动并加载夹具"] = (
            f"PASS (exe={new_exe.name}, arrival={ok_arr}, frac={frac:.3f})"
            if ok_arr else f"FAIL (exe={new_exe}, arrival={ok_arr}, frac={frac:.3f})")
        if not ok_arr:
            return m7.m7_verdict(results)
        shot("m8x_304_new_main.png")

        fdata = read_json(fil_json); pdata = read_json(proc_json); mdata = read_json(mach_json)
        fvit = fdata.get("temperature_vitrification")
        fil_ok = bool(
            fil_json.exists() and fil_info.exists()
            and fdata.get("name") == FIL_NAME and fdata.get("from") == "User"
            and fdata.get("inherits") == EXP_FIL_INHERITS
            and isinstance(fvit, list) and fvit and str(fvit[0]) == "80")
        proc_ok = bool(
            proc_json.exists() and proc_info.exists()
            and pdata.get("name") == PROC_NAME and pdata.get("from") == "User"
            and pdata.get("inherits") == EXP_PROC_INHERITS
            and pdata.get("layer_height") == "0.3"
            and pdata.get("print_settings_id") == PROC_NAME)
        mach_ok = bool(
            mach_json.exists() and mach_info.exists()
            and mdata.get("name") == MACH_NAME and mdata.get("from") == "User"
            and mdata.get("inherits") == EXP_MACH_INHERITS
            and mdata.get("printer_settings_id") == MACH_NAME)
        results["新版本启动后三类用户预设文件仍在（耗材/工艺/机器）"] = (
            f"PASS (filament={fil_json.name} {fil_json.stat().st_size}B, "
            f"process={proc_json.name} {proc_json.stat().st_size}B, "
            f"machine={mach_json.name} {mach_json.stat().st_size}B; "
            f"fil_ok={fil_ok}, proc_ok={proc_ok}, mach_ok={mach_ok})"
            if fil_ok and proc_ok and mach_ok else
            f"FAIL (fil_ok={fil_ok}, proc_ok={proc_ok}, mach_ok={mach_ok}, "
            f"fil={fdata}, proc={pdata}, mach={mdata})")

        # ---- UI (1): filament picker -> hover Custom -> Z304USERFIL ----
        slots = m8.wait_slots(session)
        print(f"{LOG} [new] slots={[(s['slot'], (s['combo'][0] if s.get('combo') else None)) for s in slots]}")
        hit = next((s for s in slots if s["slot"] == 1), None)
        fil_found = []
        fil_detail = ""
        if hit and hit.get("combo"):
            r = hit["combo"][1]
            click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, 100, 1.8)
            img = shot()
            toks, ws = ocr_tokens(img)
            cust = [w for w in ws if w[0].lower() == "custom" and w[1] < 320]
            print(f"{LOG} [new] custom word={cust}")
            if cust:
                _t, x, y, w, h = cust[0]
                px, py = x + w // 2, y + h // 2
                winutil.user32.SetCursorPos(px - 10, py); time.sleep(0.2)
                winutil.user32.SetCursorPos(px, py); time.sleep(1.4)
                img2 = shot("m8x_304_new_filament_picker.png")
                toks2, ws2 = ocr_tokens(img2)
                fil_found = [t for t in toks2 if FIL_NAME.lower() in t.lower()]
                fil_detail = (f"custom@({px},{py}), left="
                              f"{[w[0] for w in ws2 if w[1] < 320 and 430 < w[2] < 900][:24]}")
            close_popups(session, r)
        results["新版本耗材列表包含 Z304USERFIL（选择框 User presets→Custom）"] = (
            f"PASS (OCR={fil_found[0]!r}; {fil_detail}; screenshot=m8x_304_new_filament_picker.png)"
            if fil_found else f"FAIL (found={fil_found}; {fil_detail})")

        # ---- UI (2): process combo -> User presets -> Z304PROCESS ----
        py = pp.process_row_y(session)
        prec = None
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "wxWindowNR" and t.strip() and winutil.user32.IsWindowVisible(h) \
                    and py and py + 8 <= ly <= py + 70 and 20 <= lx <= 340 and (r[2] - r[0]) > 80:
                prec = r
                break
        print(f"{LOG} [new] process row_y={py} combo rect={prec}")
        proc_found = []
        proc_detail = ""
        if prec:
            click((prec[0] + prec[2]) // 2, (prec[1] + prec[3]) // 2, 100, 1.6)
            img = shot("m8x_304_new_process_list.png")
            toks, _ws = ocr_tokens(img)
            proc_found = [t for t in toks if PROC_NAME.lower() in t.lower()]
            proc_kw = [t for t in toks if any(k in t.lower() for k in ("user", "presets", "system"))][:20]
            proc_detail = f"kw={proc_kw}"
            print(f"{LOG} [new] process list hit={proc_found} kw={proc_kw}")
            close_popups(session, prec)
        results["新版本工艺列表包含 Z304PROCESS（Process 组合框→User presets）"] = (
            f"PASS (OCR={proc_found[0]!r}; {proc_detail}; screenshot=m8x_304_new_process_list.png)"
            if proc_found else f"FAIL (found={proc_found}; {proc_detail})")

        # ---- UI (3): printer combo -> User presets -> Z304MACHINE ----
        cands = []
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "wxWindowNR" and winutil.user32.IsWindowVisible(h) \
                    and 130 <= ly <= 190 and lx < 360 and (r[2] - r[0]) > 60:
                cands.append((t.strip(), r))
        print(f"{LOG} [new] printer combo candidates={cands[:6]}")
        pref = next((r for t, r in cands if "snapmaker" in t.lower() or "u1" in t.lower()), None)
        mcombo = pref or (cands[0][1] if cands else None)
        mach_found = []
        mach_detail = ""
        if mcombo:
            click((mcombo[0] + mcombo[2]) // 2, (mcombo[1] + mcombo[3]) // 2, 100, 1.6)
            img = shot("m8x_304_new_machine_list.png")
            toks, _ws = ocr_tokens(img)
            mach_found = [t for t in toks if MACH_NAME.lower() in t.lower()]
            mach_kw = [t for t in toks if any(k in t.lower() for k in ("user", "presets", "snapmaker"))][:20]
            mach_detail = f"combo={mcombo}, kw={mach_kw}"
            print(f"{LOG} [new] machine list hit={mach_found} kw={mach_kw}")
            close_popups(session, mcombo)
        results["新版本机器列表包含 Z304MACHINE（Printer 组合框→User presets）"] = (
            f"PASS (OCR={mach_found[0]!r}; {mach_detail}; screenshot=m8x_304_new_machine_list.png)"
            if mach_found else f"FAIL (found={mach_found}; {mach_detail})")
        shot("m8x_304_new_after.png")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} [new] session closed")


if __name__ == "__main__":
    raise SystemExit(main())
