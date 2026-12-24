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
#   - 共享同一 datadir（artifacts/m8x_304_upgrade_profile）：
#       * s1（旧 2.4.2）：fresh seed → 载入 mixed_filament_test.3mf；
#         slot1（Generic PETG）槽位行小按钮 → #32768 菜单首行 Edit →
#         'Material settings' 对话框 → Softening temperature 70→80 →
#         顶部软盘图标（~ (1184,272)）→ 'Save preset' 对话框（正文
#         'Save Filament as'）→ 名称 Edit 改为 Z304USERFIL → 勾 'User Preset'
#         → OK（读回 slot1 组合框显示 'Z304USERFIL'）；落盘
#         <datadir>/user/default/filament/Z304USERFIL.json（from=User,
#         inherits=Generic PETG @U1 0.8 nozzle, temperature_vitrification=80）
#         + .info；随后优雅关闭旧版；
#       * s2（新 2.5.0）：同 datadir fresh=False（保留 user/）→ 载入同一夹具 →
#         预设文件仍在；点 slot1 耗材组合框弹出双栏选择框，左栏顶部有
#         '------ User presets ------' 分组与 'Custom' 行，**hover 'Custom'**
#         右栏即列出 Z304USERFIL（OCR 命中，截图存证）。
#   - 2.4.2 保存对话框标题为 'Save preset'（正文才是 'Save Filament as'），
#     名称框是原生 Edit；'User Preset'/'OK' 是 wxWindowNR（按文本点）。
#   - 2.5.0 耗材选择框的左右两栏是独立 wxWindowNR 'panel' 顶层窗口，左栏
#     vendor/用户分组需 hover 才切换右栏（与 PITFALLS 21.3 的 2.4.1 行为一致）。
#
# 录像: artifacts/shots/m8x_304_version_upgrade_user_preset_old242/m8x_304_version_upgrade_user_preset_old242_run.mp4
#       artifacts/shots/m8x_304_version_upgrade_user_preset_new250/m8x_304_version_upgrade_user_preset_new250_run.mp4
import json
import os
import re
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
PRESET_NAME = "Z304USERFIL"
EXP_INHERITS = "Generic PETG @U1 0.8 nozzle"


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
    import m8x_123_softening_temp as c123
    from harness import launcher, winutil, export_util, mix_dialog_util as mdu
    from m3_common import MIXED_3MF, boot_session, add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    out_dir = Path(args.datadir).parent
    datadir = out_dir / "m8x_304_upgrade_profile"
    args.datadir = datadir
    if args.exe:
        new_exe = Path(args.exe)
    else:
        new_exe = Path(launcher.default_exe())
    preset_json = datadir / "user" / "default" / "filament" / f"{PRESET_NAME}.json"
    preset_info = datadir / "user" / "default" / "filament" / f"{PRESET_NAME}.info"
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

    # ===================== s1: old 2.4.2 creates user preset =====================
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

        # open slot1 Material settings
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
        print(f"{LOG} [old] editor dlg={dlg}")
        results["旧版本打开耗材预设编辑器（slot1 → Edit → Material settings）"] = (
            f"PASS (dlg={dlg[1]!r} {dlg[2]})" if dlg else "FAIL (editor not opened)")
        if not dlg:
            return m7.m7_verdict(results)
        shot("m8x_304_old_editor.png")

        lab, box = c123.softening_box(dlg)
        before = c123.read_field(dlg, lab) if lab else None
        print(f"{LOG} [old] softening label={lab} before={before}")
        changed = False
        if before and box:
            c123.type_into(before[0], before[1], "80")
            after = c123.read_field(dlg, lab)
            print(f"{LOG} [old] softening after={after}")
            changed = bool(after and after[2].strip() == "80")

        # save icon -> Save preset dialog -> name + User Preset + OK
        kids = export_util._children_texts(dlg[3])
        icons = [(r, h) for t, r, h in kids
                 if winutil.window_class(h) == "Button"
                 and (r[2] - r[0]) in range(14, 20) and (r[3] - r[1]) in range(24, 30)
                 and r[1] < dlg[2][1] + 90]
        icons.sort(key=lambda c: (abs(((c[0][0] + c[0][2]) // 2) - 1184), -c[0][0]))
        print(f"{LOG} [old] editor icons={[r for r, _h in icons]}")
        save_dlg = None
        for r, h in icons:
            click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, 80, 1.8)
            newwins = pid_windows(session, skip=(session.hwnd, dlg[3]))
            if newwins:
                h2, cls2, title2, rect2 = newwins[0]
                save_dlg = (cls2, title2, rect2, h2)
                break
        print(f"{LOG} [old] save dialog={save_dlg}")
        saved_ok = False
        if save_dlg:
            shot("m8x_304_old_save_dialog.png")
            ch = export_util._children_texts(save_dlg[3])
            er, eh = None, None
            for t2, r2, h2 in ch:
                if winutil.window_class(h2) == "Edit" and winutil.user32.IsWindowVisible(h2):
                    er, eh = r2, h2
                    break
            print(f"{LOG} [old] name edit rect={er} hwnd={eh} text={winutil.edit_text(eh) if eh else None!r}")
            if eh:
                winutil.force_set_foreground(save_dlg[3]); time.sleep(0.3)
                click((er[0] + er[2]) // 2, (er[1] + er[3]) // 2, 80, 0.4)
                mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
                time.sleep(0.15)
                mdu._send_keys([(0x2E, False), (0x2E, True)])
                time.sleep(0.2)
                mdu._send_chars(PRESET_NAME)
                time.sleep(0.4)
                print(f"{LOG} [old] name typed={winutil.edit_text(eh)!r}")
                rr, _rh = child_exact(export_util._children_texts(save_dlg[3]), "User Preset")
                print(f"{LOG} [old] User Preset radio={rr}")
                if rr:
                    click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 0.5)
                okr, _okh = child_exact(export_util._children_texts(save_dlg[3]), "OK")
                print(f"{LOG} [old] OK={okr}")
                if okr:
                    click((okr[0] + okr[2]) // 2, (okr[1] + okr[3]) // 2, 80, 3.0)
                saved_ok = not bool(winutil.user32.IsWindowVisible(save_dlg[3]))
        shot("m8x_304_old_after_save.png")
        # close editor (Cancel / X)
        c123.close_editor(dlg)
        time.sleep(1.0)
        editor_closed = not bool(winutil.user32.IsWindowVisible(dlg[3]))
        print(f"{LOG} [old] editor closed={editor_closed}")

        # verify file + json + slot combo
        pj_ok = preset_json.exists()
        data = {}
        if pj_ok:
            try:
                data = json.loads(preset_json.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:                               # noqa: BLE001
                print(f"{LOG} [old] json parse failed: {exc!r}")
        vitr = data.get("temperature_vitrification")
        json_ok = bool(
            data.get("name") == PRESET_NAME
            and data.get("from") == "User"
            and data.get("inherits") == EXP_INHERITS
            and isinstance(vitr, list) and vitr and str(vitr[0]) == "80")
        results["旧版本修改参数并保存自定义用户预设（Save Filament as → User Preset）"] = (
            f"PASS (softening 70→80: {changed}, save_dlg={save_dlg[1] if save_dlg else None!r}, "
            f"dialog closed={saved_ok}, json_ok={json_ok})"
            if changed and saved_ok and json_ok else
            f"FAIL (changed={changed}, save_dlg={save_dlg}, saved_ok={saved_ok}, "
            f"json={data})")
        results["用户预设文件落盘（user/default/filament/Z304USERFIL.json/.info）"] = (
            f"PASS ({preset_json.name}={preset_json.stat().st_size}B, "
            f"{preset_info.name} exists={preset_info.exists()}, "
            f"inherits={data.get('inherits')!r}, vitr={vitr})"
            if pj_ok and preset_info.exists() and json_ok else
            f"FAIL (json={pj_ok}, info={preset_info.exists()}, data={data})")
        slots2 = m8.wait_slots(session)
        combo1 = next((s["combo"][0] for s in slots2 if s["slot"] == 1 and s.get("combo")), "")
        print(f"{LOG} [old] slots after={[(s['slot'], (s['combo'][0] if s.get('combo') else None)) for s in slots2]}")
        results["旧版本耗材列表显示新用户预设（slot1=Z304USERFIL）"] = (
            f"PASS (slot1={combo1!r})" if combo1 == PRESET_NAME else
            f"FAIL (slot1={combo1!r})")
        shot("m8x_304_old_after.png")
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

        # files persist?
        pj2 = preset_json.exists()
        data2 = {}
        if pj2:
            try:
                data2 = json.loads(preset_json.read_text(encoding="utf-8", errors="replace"))
            except Exception:                                       # noqa: BLE001
                data2 = {}
        vitr2 = data2.get("temperature_vitrification")
        file_ok = bool(
            pj2 and preset_info.exists()
            and data2.get("name") == PRESET_NAME
            and data2.get("from") == "User"
            and isinstance(vitr2, list) and vitr2 and str(vitr2[0]) == "80")
        results["新版本启动后用户预设文件仍在（未丢失）"] = (
            f"PASS ({preset_json.name}={preset_json.stat().st_size}B, "
            f"{preset_info.name} exists={preset_info.exists()}, "
            f"name={data2.get('name')!r}, vitr={vitr2})"
            if file_ok else
            f"FAIL (json={pj2}, info={preset_info.exists()}, data={data2})")

        # UI: open slot1 picker -> hover 'Custom' -> OCR preset name
        slots = m8.wait_slots(session)
        print(f"{LOG} [new] slots={[(s['slot'], (s['combo'][0] if s.get('combo') else None)) for s in slots]}")
        hit = next((s for s in slots if s["slot"] == 1), None)
        found = []
        detail = ""
        if hit and hit.get("combo"):
            r = hit["combo"][1]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            click(cx, cy, 100, 1.8)
            img = shot()
            ws = mdu.ocr_words_img(img, scale=2, psm=6)
            cust = [w for w in ws if w[0].lower() == "custom" and w[1] < 320]
            print(f"{LOG} [new] custom word={cust}")
            if cust:
                _t, x, y, w, h = cust[0]
                px, py = x + w // 2, y + h // 2
                winutil.user32.SetCursorPos(px - 10, py); time.sleep(0.2)
                winutil.user32.SetCursorPos(px, py); time.sleep(1.4)
                img2 = shot("m8x_304_new_picker.png")
                ws2 = mdu.ocr_words_img(img2, scale=2, psm=6)
                toks2 = [w[0] for w in ws2]
                found = [t for t in toks2 if PRESET_NAME.lower() in t.lower()]
                left = [(w[0], w[1], w[2]) for w in ws2 if w[1] < 320 and 430 < w[2] < 900]
                detail = (f"custom@({px},{py}), left={[t for t, _x, _y in left][:30]}")
                print(f"{LOG} [new] hover custom tokens={toks2[:120]}")
            for k in (0x1B,):
                winutil.user32.keybd_event(k, 0, 0, 0); time.sleep(0.06)
                winutil.user32.keybd_event(k, 0, 2, 0); time.sleep(0.4)
        results["新版本耗材列表用户预设分组包含 Z304USERFIL（选择框 Custom）"] = (
            f"PASS (OCR={found[0]!r}; {detail}; screenshot=m8x_304_new_picker.png)"
            if found else f"FAIL (found={found}; {detail})")
        shot("m8x_304_new_after.png")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} [new] session closed")


if __name__ == "__main__":
    raise SystemExit(main())
