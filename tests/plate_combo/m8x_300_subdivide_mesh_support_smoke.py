#!/usr/bin/env python3
# m8x_300_subdivide_mesh_support_smoke.py — 飞书基线 #300（冒烟, P0）
# feishu: baseline#300
# 行文: 软件已启动；导入模型并已生成支撑结构；选中模型（含支撑）右键查看
#       「细分网格」选项状态；尝试执行细分。
# 预期:
#       1、明确细分操作是否包含支撑。
#       2、仅细分模型，支撑不受影响且与模型贴合度正常。
#       3、无报错或支撑结构异常。
#
# 实测口径（12-22，最新包 orca250_1220_94d7c44）：
#   - 模型 = Add Handy models > 3DBenchy：Size 60.001×31.004×48mm，
#     Volume 15550.4mm³，Triangles 225154；Support 页 Enable support
#     勾选后 echo enable_support=1 / support_type=tree(auto) /
#     support_threshold_angle=30；
#   - 基准切片（含支撑）：G-code 5,007,442 字节，Support 42965 条 /
#     17112.6mm + Support interface 2784 条 / 958.8mm（支撑类合计
#     45749 条 / 18071.4mm）；
#   - 右键对象（3DBenchy 约屏幕 (1170,527)）菜单：Clone / Fix Model /
#     Simplify Model / Subdivision mesh(Lost color) / Mesh boolean / ...
#     「Subdivision mesh(Lost color)」为子菜单，含 Global Subdivision /
#     Local Subdivision；点击 Global Subdivision 直接执行一次全局细分，
#     无对话框/报错；
#   - 细分后：对象仍为 1 个（支撑不是独立网格对象），Triangles
#     225154→900616（约 4×），Size 60.001×31.0036×48mm（外形不变），
#     Volume 15550.4→16291.3mm³（细分曲面重建导致体积略变）；
#   - 细分后重新切片（支撑设置不变 enable_support=1/tree(auto)/30）：
#     G-code 7,988,367 字节，Support 50910 条 + Support interface 6416 条
#     = 57326 条，支撑仍完整生成且带界面层，无报错/异常；
#   - 结论：细分仅作用于模型网格（“含支撑”指场景中已启用/已生成支撑），
#     支撑不是可细分对象；细分后切片按新模型重新生成支撑，设置与结构
#     正常、仍贴合模型。
#
# 录像: artifacts/shots/m8x_300_subdivide_mesh_support_smoke/m8x_300_subdivide_mesh_support_smoke_run.mp4
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x300]"
TRI_RE = re.compile(r"Triangles:\s*(\d+)")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
ECHO_KEYS = ("enable_support", "support_type", "support_threshold_angle",
             "print_settings_id", "filament_type", "layer_height")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) in ECHO_KEYS and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    layers = 0
    cur = "?"
    x = y = None
    type_moves = Counter()
    type_len = Counter()
    support_z = []
    z = 0.0
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layers += 1
            continue
        if s.startswith(";TYPE:"):
            cur = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                z = float(s[3:])
            except ValueError:
                pass
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        mz = re.search(r"\bZ(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if mz:
            try:
                z = float(mz.group(1))
            except ValueError:
                pass
        if e > 0 and nx is not None and ny is not None:
            seg = math.hypot(nx - x, ny - y) if x is not None else 0.0
            type_moves[cur] += 1
            type_len[cur] += seg
            if "support" in cur.lower():
                support_z.append(z)
        x, y = nx, ny
    support_moves = sum(v for k, v in type_moves.items()
                        if "support" in k.lower())
    support_len = sum(v for k, v in type_len.items()
                      if "support" in k.lower())
    return {
        "echo": echo, "lines": len(lines), "layers": layers,
        "type_moves": dict(type_moves),
        "type_len": {k: round(v, 1) for k, v in type_len.items()},
        "support_moves": support_moves,
        "support_len": round(support_len, 1),
        "support_interface_moves": type_moves.get("Support interface", 0),
        "support_z": (min(support_z), max(support_z)) if support_z else None,
    }


def info_triangles(session):
    import m7_common as m7
    info = m7.object_info_text(session)
    m = TRI_RE.search(info or "")
    return (int(m.group(1)) if m else None), info


def near(label, x):
    return x and any(q in x.lower() for q in label)


def find_object_menu_point(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil
    cands = [(x, y) for x, y in m7.find_centroids(session, limit=8)
             if y < 850]
    cands += [(1170, 527), (1172, 521), (1172, 500), (1100, 500)]
    seen = set()
    for cx, cy in cands:
        if (cx, cy) in seen:
            continue
        seen.add((cx, cy))
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        winutil.real_right_click_screen(sx, sy)
        got = c152._poll_menu_at(session, sx, sy, timeout_s=3.0)
        if not got:
            continue
        labels = [(i, l) for i, l in m7.list_menu(got[1])]
        print(f"{LOG} right-click ({cx},{cy}) labels={labels[:8]}")
        if any("subdiv" in l.lower() for _i, l in labels):
            return (cx, cy), got, labels
        m7.dismiss_menus(session)
        time.sleep(0.4)
    return None, None, []


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, mixing_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "m8x_300_g0.gcode"
    g1 = out_dir / "m8x_300_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_b = c290.add_benchy(session)
        time.sleep(2.0)
        tri0, info0 = info_triangles(session)
        benchy_ok = bool(ok_b and tri0 and tri0 > 100000
                         and "3dbenchy" in info0.lower())
        results["添加3DBenchy模型"] = (
            f"PASS (triangles={tri0}, info={info0[:100]!r})"
            if benchy_ok else
            f"FAIL (add={ok_b}, triangles={tri0}, info={info0[:140]!r})")
        if not results["添加3DBenchy模型"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 1) enable support and slice baseline (precondition: supports)
        prep_ok = c238.switch_to_prepare(session)
        time.sleep(1.2)
        tab_ok = pp.click_tab(session, "Support", "support")
        ok_en, b_en, a_en, etxt = c279.set_enable_support(session, True)
        print(f"{LOG} prepare={prep_ok} support_tab={tab_ok} "
              f"enable_support={ok_en} {b_en}->{a_en} row={etxt!r}")
        sliced0 = c290.slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        a0 = parse_gcode(g0) if ok0 else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']}")
            print(f"{LOG} baseline size={g0.stat().st_size} "
                  f"layers={a0['layers']} support_moves={a0['support_moves']} "
                  f"support_len={a0['support_len']} "
                  f"support_interface={a0['support_interface_moves']} "
                  f"support_z={a0['support_z']}")
        base_ok = bool(
            a0 and ok_en and a0["echo"].get("enable_support") == "1"
            and a0["echo"].get("support_type") == "tree(auto)"
            and a0["support_moves"] > 1000
            and a0["support_interface_moves"] > 100
            and a0["support_z"] is not None)
        results["基准切片生成支撑（enable_support=1/tree(auto)）"] = (
            f"PASS (size={g0.stat().st_size}, layers={a0['layers']}, "
            f"support_moves={a0['support_moves']}, "
            f"support_len={a0['support_len']}mm, "
            f"interface={a0['support_interface_moves']}, "
            f"support_z={a0['support_z']})"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, export={ok0}, enable={ok_en}, "
            f"echo={a0['echo'] if a0 else None}, "
            f"support_moves={a0['support_moves'] if a0 else None}, "
            f"interface={a0['support_interface_moves'] if a0 else None}, "
            f"support_z={a0['support_z'] if a0 else None})")
        if not results["基准切片生成支撑（enable_support=1/tree(auto)）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 2) Prepare -> right-click object -> Subdivision mesh submenu
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        pt, got, labels = find_object_menu_point(session)
        subdiv_row = next((l for _i, l in labels
                           if "subdiv" in l.lower()), None)
        menu_ok = bool(pt and got and subdiv_row)
        # open submenu (hover)
        nested = None
        sub_items = []
        if got:
            nested = m7.click_menu_row(session, got[0], got[1],
                                       "Subdivision", nested=True)
            if nested:
                _idx, (shwnd, shmenu) = nested
                sub_items = [(i, l) for i, l in m7.list_menu(shmenu)]
        print(f"{LOG} menu point={pt} labels={labels[:8]} "
              f"subdiv_row={subdiv_row!r} nested={bool(nested)} "
              f"sub_items={sub_items}")
        options_ok = bool(
            menu_ok and sub_items
            and any("global subdivision" in l.lower() for _i, l in sub_items)
            and any("local subdivision" in l.lower() for _i, l in sub_items))
        results["右键查看「细分网格」选项（Global/Local Subdivision）"] = (
            f"PASS (point={pt}, row={subdiv_row!r}, submenu={sub_items})"
            if options_ok else
            f"FAIL (point={pt}, row={subdiv_row!r}, "
            f"submenu={sub_items}, labels={labels[:8]})")
        if not options_ok:
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)

        # 3) execute Global Subdivision
        _idx, (shwnd, shmenu) = nested
        pick = next(((i, l) for i, l in sub_items
                     if "global subdivision" in l.lower()), sub_items[0])
        from m7_common import _menu_item_rect
        mr = _menu_item_rect(shwnd, shmenu, pick[0])
        tops_before = [(c, t) for c, t, r, h in mixing_util.toplevel(session.pid)
                       if h != session.hwnd and c == "#32770"]
        clicked = False
        if mr:
            cx, cy = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.35)
            winutil.real_click_screen(cx, cy)
            clicked = True
            time.sleep(1.0)
        tri1 = None
        info1 = ""
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            tri1, info1 = info_triangles(session)
            if tri1 and tri0 and tri1 >= int(tri0 * 2):
                break
            time.sleep(0.6)
        tops_after = [(c, t) for c, t, r, h in mixing_util.toplevel(session.pid)
                      if h != session.hwnd and c == "#32770"]
        print(f"{LOG} clicked {pick[1]!r} at {(cx, cy) if mr else None} "
              f"tri0={tri0} tri1={tri1} info1={info1[:180]!r} "
              f"tops_before={tops_before} tops_after={tops_after}")
        subdiv_ok = bool(
            clicked and tri0 and tri1
            and 3.5 * tri0 <= tri1 <= 4.5 * tri0
            and not tops_after
            and bool(info1))
        results["执行全局细分（仅模型细分，三角形≈4×）"] = (
            f"PASS (Triangles {tri0}→{tri1} ({tri1/tri0:.2f}×), "
            f"info={info1[:120]!r}, 无对话框/报错, 支撑非独立网格对象)"
            if subdiv_ok else
            f"FAIL (clicked={clicked}, pick={pick}, tri {tri0}→{tri1}, "
            f"tops_after={tops_after}, info1={info1[:160]!r})")
        if not subdiv_ok:
            return m7.m7_verdict(results)

        # 4) re-slice with support unchanged; check support normal
        print(f"{LOG} prepare3={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        sliced1 = c290.slice_export(session, g1, "after")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} after echo={a1['echo']}")
            print(f"{LOG} after size={g1.stat().st_size} "
                  f"layers={a1['layers']} support_moves={a1['support_moves']} "
                  f"support_len={a1['support_len']} "
                  f"support_interface={a1['support_interface_moves']} "
                  f"support_z={a1['support_z']}")
        support_ok = bool(
            a1 and a1["echo"].get("enable_support") == "1"
            and a1["echo"].get("support_type") == a0["echo"].get("support_type")
            and a1["echo"].get("support_threshold_angle")
            == a0["echo"].get("support_threshold_angle")
            and a1["support_moves"] > 1000
            and a1["support_interface_moves"] > 100
            and a1["support_z"] is not None
            and a1["support_z"][0] <= a0["support_z"][0] + 5.0
            and a1["support_z"][1] >= a0["support_z"][1] - 5.0)
        # support not subdivided as separate object: one EXCLUDE_OBJECT_DEFINE,
        # support still regenerated for subdivided model
        body = "\n".join(g1.read_text(errors="replace").splitlines()
                         if ok1 else [])
        one_obj = body.count("EXCLUDE_OBJECT_DEFINE") == 1
        results["细分后切片：支撑设置/结构正常且仍贴合模型"] = (
            f"PASS (size={g1.stat().st_size}, layers={a1['layers']}, "
            f"support {a0['support_moves']}→{a1['support_moves']} moves, "
            f"support_len {a0['support_len']}→{a1['support_len']}mm, "
            f"interface {a0['support_interface_moves']}→"
            f"{a1['support_interface_moves']}, support_z "
            f"{a0['support_z']}→{a1['support_z']}, "
            f"echo enable=1/tree(auto) 不变, 模型对象数=1={one_obj}, 无报错)"
            if sliced1 and ok1 and support_ok and one_obj else
            f"FAIL (slice={sliced1}, export={ok1}, "
            f"echo={a1['echo'] if a1 else None}, "
            f"support_moves={a1['support_moves'] if a1 else None}, "
            f"interface={a1['support_interface_moves'] if a1 else None}, "
            f"support_z={a1['support_z'] if a1 else None}, "
            f"base_z={a0['support_z']}, one_obj={one_obj})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
