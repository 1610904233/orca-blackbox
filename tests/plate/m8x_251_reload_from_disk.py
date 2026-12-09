#!/usr/bin/env python3
# m8x_251_reload_from_disk.py — 飞书基线 #251（模型右键菜单, P1）
# feishu: baseline#251
# 行文: 对象由外部 STL 导入，磁盘同名文件已修改（20mm→30mm）→ 选中右键
#       → 从磁盘重新加载 → 观察对象几何
# 预期: 对象按磁盘最新文件重新加载，尺寸变为 30mm；文件被删则明确报错
#
# probe_250_reload 实证：
#   文件改为 30mm → Reload from disk **静默重载**（信息面板 30x30x30 /
#   volume 27000 / 12 三角形；存盘 dims (30,30,30)）。
#   文件删除后再点 → 弹 "Please select a file:" 定位对话框（无崩溃），
#   对象保持 30mm。
#
# 断言全部走存盘 3mf 尺寸 + 信息面板 + 对话框标题。
#
# 录像: artifacts/shots/m8x_251_reload_from_disk/m8x_251_reload_from_disk_run.mp4
import math
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x251]"
SRC = HERE / "artifacts" / "reload_src.stl"
FACES = [
    (0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
    (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3),
]


def write_cube_stl(path, size):
    verts = []
    for x in (-size / 2, size / 2):
        for y in (-size / 2, size / 2):
            for z in (0.0, size):
                verts.append((x, y, z))

    def nrm(a, b, c):
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
             u[0] * v[1] - u[1] * v[0]]
        ln = math.sqrt(sum(q * q for q in n)) or 1.0
        return [q / ln for q in n]

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"orca-blackbox reload fixture".ljust(80, b" "))
        f.write(struct.pack("<I", len(FACES)))
        for idx in FACES:
            a, b, c = (verts[i] for i in idx)
            f.write(struct.pack("<3f", *nrm(a, b, c)))
            for v in (a, b, c):
                f.write(struct.pack("<3f", *v))
            f.write(struct.pack("<H", 0))


def reload_row(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in ((1173, 536), (1172, 521), (1173, 550), (1160, 530),
                   (1185, 530)):
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.5)
        winutil.real_right_click_screen(sx, sy)
        got = c152._poll_menu_at(session, sx, sy, timeout_s=2.5)
        if not got:
            continue
        labels = [l for _i, l in m7.list_menu(got[1])]
        if any("reload" in (r or "").lower() for r in labels):
            print(f"{LOG} object menu @({cx},{cy}) rows={labels[:14]}")
            if any("reload from disk" in (r or "").lower()
                   for r in labels):
                return got
        m7.dismiss_menus(session)
    return None


def click_reload(session):
    import m7_common as m7
    got = reload_row(session)
    if not got:
        return None
    idx = m7.click_menu_row(session, got[0], got[1], "Reload from disk")
    m7.dismiss_menus(session)
    print(f"{LOG} reload row idx={idx}")
    return idx


def close_dialog(session, hwnd):
    import m7_common as m7
    from harness import winutil
    m7.click_dialog_button(hwnd, "cancel")
    time.sleep(1.0)
    if m7.wait_dialog(session.pid, timeout_s=1.0):
        winutil.user32.PostMessageW(hwnd, 0x0111, 2, 0)      # IDCANCEL
        winutil.user32.PostMessageW(hwnd, 0x0100, 0x1B, 0)   # ESC down
        winutil.user32.PostMessageW(hwnd, 0x0101, 0x1B, 0)   # ESC up
        time.sleep(1.0)


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
    import m8x_241_auto_orient as c241
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    write_cube_stl(SRC, 20.0)
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        c158.import_model(session, SRC)
        time.sleep(3.0)
        p0 = Path(args.datadir).parent / "m8x_251_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        t0 = [i["dims"] for i in c241.parse_project(p0)]
        print(f"{LOG} P0 dims={t0}")
        results["导入 20mm STL（P0）"] = (
            f"PASS ({t0})" if t0 == [(20.0, 20.0, 20.0)]
            else f"FAIL (dims={t0})")
        if t0 != [(20.0, 20.0, 20.0)]:
            return m7.m7_verdict(results)

        write_cube_stl(SRC, 30.0)
        results["磁盘文件改为 30mm"] = "PASS"
        idx = click_reload(session)
        results["对象右键菜单含 从磁盘重新加载"] = (
            f"PASS (row={idx})" if idx is not None else "FAIL")
        if idx is None:
            return m7.m7_verdict(results)
        time.sleep(3.0)
        info1 = m7.object_info_text(session)
        print(f"{LOG} info1={info1[:100]!r}")
        p1 = Path(args.datadir).parent / "m8x_251_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        t1 = [i["dims"] for i in c241.parse_project(p1)]
        print(f"{LOG} P1 dims={t1}")
        results["重载后尺寸 30mm（3mf）"] = (
            f"PASS ({t1})" if t1 == [(30.0, 30.0, 30.0)]
            else f"FAIL (dims={t1})")
        results["重载后信息面板 30x30x30"] = (
            "PASS" if "30 x 30" in info1.lower() else
            f"FAIL (info={info1[:70]!r})")

        # missing-file branch: the app asks to locate the file, no crash
        SRC.unlink(missing_ok=True)
        results["删除磁盘文件"] = "PASS"
        idx2 = click_reload(session)
        dlg = None
        if idx2 is not None:
            dlg = m7.wait_dialog(session.pid, timeout_s=6.0,
                                 title_substr="select a file")
        print(f"{LOG} missing-file dialog={dlg and dlg[1]!r}")
        results["文件被删后重载：提示选择文件"] = (
            f"PASS ({dlg[1]!r})" if dlg else "FAIL (no dialog)")
        if dlg:
            close_dialog(session, dlg[3])
        p2 = Path(args.datadir).parent / "m8x_251_p2.3mf"
        if not c241.save_project(session, p2):
            results["另存 P2"] = "FAIL"
            return m7.m7_verdict(results)
        t2 = [i["dims"] for i in c241.parse_project(p2)]
        print(f"{LOG} P2 dims={t2}")
        results["提示后对象不变、不崩溃"] = (
            f"PASS ({t2})" if t2 == [(30.0, 30.0, 30.0)]
            else f"FAIL (dims={t2})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
