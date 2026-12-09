# -*- coding: utf-8 -*-
"""Fusion 360 自动建模脚本 —— 智能冰箱贴外壳（Rev.G，以《智能冰箱贴尺寸图.dxf》为准）

用法：
1. Fusion 360 → 实用程序 → 脚本和附加模块 → 脚本页 → + → 选择本文件 → 运行
2. 尺寸全部来自同目录 product_params.json；改 JSON 后重新运行即全模型联动
3. 自动导出 STEP / STL 到本文件所在目录

坐标系：原点=机身背面左下角；X 向右 0→133；Y 向上 0→78；Z 向正面 0→10。
单位：JSON 与本文均为 mm，Fusion 内部统一 cm（×0.1）。

Rev.G 相对旧版的关键修正：
- 外形 122→133，圆角 R8→R4
- 旋钮由"右侧面沿 X 凸出"改为"正面沿 Z 凸出"（依据正视图 φ24 圆 + 底视图凸出投影）
- 旋钮凸出 3→5
- 导光杯由实心圆盘改为真正的环形（按 profileLoops 取环）
- 扬声器孔由贯穿改为盲孔深 3.5，并补 20×12×2.8 腔体
- USB-C 由"贯穿整个厚度"改为底边 9×3.3 开口 + 10.5 导向通道
- 麦克风孔移至右区顶部，3 孔间距 2.6，中心 X=112.9
- 新增电池仓 68×50×5

本轮建 L1 外形级特征。卡扣与板框定位柱属 L2 结构级，DXF 未给几何，
参数已入 JSON（clip / pcb），暂不建模，避免造出"看着对但不可装配"的结构。
"""

import adsk.core
import adsk.fusion
import traceback
import math
import os
import json

MM = 0.1

DEFAULT_PARAMS = {
    "body": {"w": 133.0, "h": 78.0, "t": 10.0, "corner_r": 4.0},
    "display": {"aa_w": 84.8, "aa_h": 63.8, "x": 8.0, "y": 7.1,
                "corner_r": 3.0, "pocket_depth": 2.0, "glass_t": 2.0},
    "knob": {"d": 24.0, "protrude": 5.0, "cx": 112.9, "cy": 32.0,
             "ring_d": 28.0, "ring_protrude": 1.0},
    "speaker": {"hole_d": 1.2, "rows": [6, 7, 6], "pitch_x": 2.6, "pitch_y": 2.4,
                "mid_y": 7.1, "cx": 112.9, "hole_depth": 3.5,
                "body_w": 20.0, "body_h": 12.0, "body_t": 2.8, "body_bottom": 6.0},
    "mic": {"hole_d": 0.8, "pitch": 2.6, "cx": 112.9, "count": 3, "depth": 1.0},
    "usbc": {"w": 9.0, "h": 3.3, "cx": 112.9, "tunnel_depth": 10.5},
    "magnet": {"d": 12.0, "depth": 2.0, "edge": 13.0},
    "battery": {"w": 68.0, "h": 50.0, "t": 5.0, "left": 15.8, "y_center": 39.0},
    "export": {"step": True, "stl": True},
}


def load_params():
    """按优先级查找 product_params.json。

    Fusion 通过「模块和附加模块」注册脚本时可能把脚本复制到
    %appdata%\\Autodesk\\Autodesk Fusion 360\\API\\Scripts\\，
    此时脚本同目录不再有 JSON，故保留项目原路径作为兜底。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "product_params.json"),
        r"D:\LLM\workbuddy\项目\智能冰箱贴\03_脚本与工具\product_params.json",
    ]
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = {}
            for k, v in DEFAULT_PARAMS.items():
                merged[k] = dict(v)
                if isinstance(data.get(k), dict):
                    merged[k].update(data[k])
            return merged, path
        except Exception:
            continue
    return {k: dict(v) for k, v in DEFAULT_PARAMS.items()}, "内置默认值"


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox("请先在 Fusion 中打开一个设计文档再运行本脚本。")
            return

        P, src = load_params()
        B, D, K = P["body"], P["display"], P["knob"]
        S, M, U = P["speaker"], P["mic"], P["usbc"]
        G, BAT = P["magnet"], P["battery"]
        W, H, T, R = B["w"], B["h"], B["t"], B["corner_r"]

        try:
            design.fusionUnitsManager.distanceDisplayUnits = \
                adsk.fusion.DistanceDisplayUnits.MillimeterDisplayUnits
        except Exception:
            pass

        root = design.rootComponent

        # 幂等：删除上次运行残留，避免反复重建时实体/草图堆叠导致重复几何。
        # 顺序：特征 → 草图 → 构造平面（倒序消依赖）；默认基准面不属于这些集合，不会误删。
        for coll in (root.features.extrudeFeatures, root.sketches,
                     root.constructionPlanes):
            for i in range(coll.count - 1, -1, -1):
                try:
                    coll.item(i).deleteMe()
                except Exception:
                    pass

        sketches = root.sketches
        planes = root.constructionPlanes
        extrudes = root.features.extrudeFeatures
        ops_new = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
        ops_cut = adsk.fusion.FeatureOperations.CutFeatureOperation

        def pt3(x, y, z=0.0):
            return adsk.core.Point3D.create(x, y, z)

        def plane_at(base, off_cm):
            pi_ = planes.createInput()
            pi_.setByOffset(base, adsk.core.ValueInput.createByReal(off_cm))
            return planes.add(pi_)

        def plane_at_y(target_y_cm):
            """从 xZ 基准面偏移到绝对 Y=target_y_cm。
            不依赖 xZ 平面法线方向假设：创建后读回 origin.y 验证，
            不符则删除并用相反符号重建。对称拉伸要求草图平面精确落在实体表面。"""
            created = []
            for sign in (1.0, -1.0):
                try:
                    pi_ = planes.createInput()
                    pi_.setByOffset(
                        root.xZConstructionPlane,
                        adsk.core.ValueInput.createByReal(sign * abs(target_y_cm)))
                    pl = planes.add(pi_)
                    created.append(pl)
                    try:
                        if abs(pl.geometry.origin.y - target_y_cm) < 1e-3:
                            return pl
                    except Exception:
                        pass
                except Exception:
                    continue
            for pl in created[:-1]:
                try:
                    pl.deleteMe()
                except Exception:
                    pass
            return created[-1] if created else root.xZConstructionPlane

        def line(sk, p1, p2):
            sk.sketchCurves.sketchLines.addByTwoPoints(p1, p2)

        def arc(sk, c, start, sweep):
            # c / start 传入的是世界 mm 坐标，必须与 line() 一样乘 MM 转 cm，
            # 否则圆弧画在 10 倍远处，与直线断开 → 轮廓破碎 → Extrude 报非法 profile。
            sk.sketchCurves.sketchArcs.addByCenterStartSweep(
                pt3(c[0] * MM, c[1] * MM, c[2] * MM),
                pt3(start[0] * MM, start[1] * MM, start[2] * MM),
                sweep)

        def rounded_rect(sk, x0, y0, x1, y1, r):
            """世界 mm 圆角矩形（逆时针）；r<=0 退化为直角矩形"""
            if r <= 0:
                line(sk, pt3(x0 * MM, y0 * MM), pt3(x1 * MM, y0 * MM))
                line(sk, pt3(x1 * MM, y0 * MM), pt3(x1 * MM, y1 * MM))
                line(sk, pt3(x1 * MM, y1 * MM), pt3(x0 * MM, y1 * MM))
                line(sk, pt3(x0 * MM, y1 * MM), pt3(x0 * MM, y0 * MM))
                return
            line(sk, pt3((x0 + r) * MM, y0 * MM), pt3((x1 - r) * MM, y0 * MM))
            arc(sk, (x1 - r, y0 + r, 0), (x1 - r, y0, 0), math.pi / 2)
            line(sk, pt3(x1 * MM, (y0 + r) * MM), pt3(x1 * MM, (y1 - r) * MM))
            arc(sk, (x1 - r, y1 - r, 0), (x1, y1 - r, 0), math.pi / 2)
            line(sk, pt3((x1 - r) * MM, y1 * MM), pt3((x0 + r) * MM, y1 * MM))
            arc(sk, (x0 + r, y1 - r, 0), (x0 + r, y1, 0), math.pi / 2)
            line(sk, pt3(x0 * MM, (y1 - r) * MM), pt3(x0 * MM, (y0 + r) * MM))
            arc(sk, (x0 + r, y0 + r, 0), (x0, y0 + r, 0), math.pi / 2)

        def circle_at(sk, wx, wy, r_mm):
            sk.sketchCurves.sketchCircles.addByCenterRadius(
                pt3(wx * MM, wy * MM), r_mm * MM)

        def all_profiles(sk):
            col = adsk.core.ObjectCollection.create()
            for i in range(sk.profiles.count):
                col.add(sk.profiles.item(i))
            return col

        def cut_all(sk, dist_cm):
            ei = extrudes.createInput(all_profiles(sk), ops_cut)
            ei.setDistanceExtent(False, adsk.core.ValueInput.createByReal(dist_cm))
            ei.isSolid = True
            return extrudes.add(ei)

        def cut_all_sym(sk, dist_cm):
            """对称切割：草图平面须贴在实体表面，向两侧各切 dist_cm，
            实体外的那半自动忽略 → 实际切进实体深度 = dist_cm，方向无关。
            用于从外表面向内开的槽/孔（USB-C、麦克风），规避单向拉伸方向不确定。"""
            ei = extrudes.createInput(all_profiles(sk), ops_cut)
            ei.setDistanceExtent(True, adsk.core.ValueInput.createByReal(dist_cm))
            ei.isSolid = True
            return extrudes.add(ei)

        def new_body(sk, dist_cm, axis_idx, ref_cm, name):
            """新实体，自动校验拉伸方向；伸反则删除重试"""
            for d in (dist_cm, -dist_cm):
                feat = None
                try:
                    ei = extrudes.createInput(all_profiles(sk), ops_new)
                    ei.setDistanceExtent(False, adsk.core.ValueInput.createByReal(d))
                    ei.isSolid = True
                    feat = extrudes.add(ei)
                    body = feat.bodies.item(0)
                    bb = body.boundingBox
                    lo = (bb.minPoint.x, bb.minPoint.y, bb.minPoint.z)[axis_idx]
                    hi = (bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z)[axis_idx]
                    if hi > ref_cm + abs(d) * 0.5 or lo < ref_cm - abs(d) * 0.5:
                        body.name = name
                        return body
                    feat.deleteMe()
                except Exception:
                    if feat:
                        try:
                            feat.deleteMe()
                        except Exception:
                            pass
                    continue
            return None

        def world_to_sketch(sk, wx, wy, wz):
            # 最新版 Fusion 移除了 Sketch.modelToSketchTransform 属性，
            # 官方替代为 modelToSketchSpace(modelCoordinate) 方法。
            # 传入的模型空间坐标已是 cm（乘过 MM），返回值即草图空间坐标。
            p = pt3(wx * MM, wy * MM, wz * MM)
            return sk.modelToSketchSpace(p)

        # ========== 1. 机身 ==========
        sk = sketches.add(root.xYConstructionPlane)
        sk.name = "机身轮廓"
        rounded_rect(sk, 0, 0, W, H, R)
        ei = extrudes.createInput(all_profiles(sk), ops_new)
        ei.setDistanceExtent(False, adsk.core.ValueInput.createByReal(T * MM))
        ei.isSolid = True
        shell = extrudes.add(ei).bodies.item(0)
        shell.name = "机身外壳"

        # ========== 2. 屏幕凹槽（正面向内 pocket_depth） ==========
        sx0, sy0 = D["x"], D["y"]
        sx1, sy1 = sx0 + D["aa_w"], sy0 + D["aa_h"]
        z_scr = (T - D["pocket_depth"]) * MM
        pl_scr = plane_at(root.xYConstructionPlane, z_scr)
        sk = sketches.add(pl_scr)
        sk.name = "屏幕开窗"
        rounded_rect(sk, sx0, sy0, sx1, sy1, D["corner_r"])
        cut_all(sk, D["pocket_depth"] * MM)

        # ========== 3. 屏幕本体（独立实体，填满凹槽） ==========
        sk = sketches.add(pl_scr)
        sk.name = "屏幕本体"
        rounded_rect(sk, sx0, sy0, sx1, sy1, D["corner_r"])
        screen = new_body(sk, D["pocket_depth"] * MM, 2, z_scr, "墨水屏")
        if screen:
            try:
                lib = app.materialLibraries.itemByName("Fusion 360 Appearance Library")
                if lib:
                    for ap in lib.appearances:
                        if "Matte (Black)" in ap.name or "Black, Matte" in ap.name:
                            screen.appearance = ap
                            break
            except Exception:
                pass

        # ========== 4. 旋钮 + 导光环（正面 Z=T，沿 +Z 凸出） ==========
        pl_front = plane_at(root.xYConstructionPlane, T * MM)
        sk = sketches.add(pl_front)
        sk.name = "旋钮"
        circle_at(sk, K["cx"], K["cy"], K["d"] / 2.0)
        new_body(sk, K["protrude"] * MM, 2, T * MM, "旋钮")

        sk = sketches.add(pl_front)
        sk.name = "LED导光环"
        circle_at(sk, K["cx"], K["cy"], K["ring_d"] / 2.0)
        circle_at(sk, K["cx"], K["cy"], K["d"] / 2.0)
        ring_pf = None
        for i in range(sk.profiles.count):
            pf = sk.profiles.item(i)
            try:
                if pf.profileLoops.count >= 2:
                    ring_pf = pf
                    break
            except Exception:
                pass
        try:
            ei = extrudes.createInput(ring_pf if ring_pf else all_profiles(sk),
                                      ops_new)
            ei.setDistanceExtent(
                False, adsk.core.ValueInput.createByReal(K["ring_protrude"] * MM))
            ei.isSolid = True
            rb = extrudes.add(ei).bodies.item(0)
            rb.name = "LED导光环"
        except Exception:
            pass

        # ========== 5. 磁铁沉孔（背面 Z=0 向内 depth） ==========
        sk = sketches.add(root.xYConstructionPlane)
        sk.name = "磁铁沉孔"
        for mx in (G["edge"], W - G["edge"]):
            for my in (G["edge"], H - G["edge"]):
                circle_at(sk, mx, my, G["d"] / 2.0)
        cut_all(sk, G["depth"] * MM)

        # ========== 6. 扬声器盲孔阵 6+7+6（深 hole_depth，非贯穿） ==========
        z_spk = (T - S["hole_depth"]) * MM
        sk = sketches.add(plane_at(root.xYConstructionPlane, z_spk))
        sk.name = "扬声器孔阵"
        rows = S["rows"]
        mid = S["mid_y"]
        n_mid = rows[1]
        for i in range(n_mid):
            circle_at(sk, S["cx"] + (i - (n_mid - 1) / 2.0) * S["pitch_x"],
                      mid, S["hole_d"] / 2.0)
        for y_row in (mid + S["pitch_y"], mid - S["pitch_y"]):
            n = rows[0]
            for i in range(n):
                circle_at(sk, S["cx"] + (i - (n - 1) / 2.0) * S["pitch_x"],
                          y_row, S["hole_d"] / 2.0)
        cut_all(sk, S["hole_depth"] * MM)

        # ========== 7. 扬声器腔体 20×12×2.8 ==========
        z_cav = (T - S["body_t"]) * MM
        sk = sketches.add(plane_at(root.xYConstructionPlane, z_cav))
        sk.name = "扬声器腔体"
        cx0 = S["cx"] - S["body_w"] / 2.0
        cy0 = S["body_bottom"]
        rounded_rect(sk, cx0, cy0, cx0 + S["body_w"], cy0 + S["body_h"], 1.0)
        cut_all(sk, S["body_t"] * MM)

        # ========== 8. USB-C 开口（底边 Y=0，9×3.3，深 tunnel_depth） ==========
        # 草图直接放在 Y=0 的 xZ 基准面（即机身底边表面），对称拉伸 tunnel_depth：
        # 沿 +Y/-Y 各切一半，机身外的 -Y 半自动忽略，实际从底边向内切 10.5。
        # 这样不依赖构造平面法线方向，也不会误穿整个厚度。
        sk = sketches.add(root.xZConstructionPlane)
        sk.name = "USB-C开口"
        ux0 = U["cx"] - U["w"] / 2.0
        ux1 = U["cx"] + U["w"] / 2.0
        uz0 = (T - U["h"]) / 2.0
        uz1 = uz0 + U["h"]
        corners = [world_to_sketch(sk, ux0, 0, uz0),
                   world_to_sketch(sk, ux1, 0, uz0),
                   world_to_sketch(sk, ux1, 0, uz1),
                   world_to_sketch(sk, ux0, 0, uz1)]
        for i in range(4):
            line(sk, corners[i], corners[(i + 1) % 4])
        cut_all_sym(sk, U["tunnel_depth"] * MM)

        # ========== 9. 顶部麦克风孔 3×φ0.8（盲孔，沿 -Y） ==========
        # 草图放在顶面 Y=H 的 XZ 平面（探测得到正确位置），
        # 对称拉伸 depth：机身外的 +Y 半忽略，实际从顶面向内切 1.0。
        pl_mic = plane_at_y(H * MM)
        sk = sketches.add(pl_mic)
        sk.name = "麦克风孔"
        n_mic = M["count"]
        for i in range(n_mic):
            mx = M["cx"] + (i - (n_mic - 1) / 2.0) * M["pitch"]
            sk.sketchCurves.sketchCircles.addByCenterRadius(
                world_to_sketch(sk, mx, H, T / 2.0), (M["hole_d"] / 2.0) * MM)
        cut_all_sym(sk, M["depth"] * MM)

        # ========== 10. 电池仓（背面向内 battery.t） ==========
        bx0 = BAT["left"]
        by0 = BAT["y_center"] - BAT["h"] / 2.0
        sk = sketches.add(root.xYConstructionPlane)
        sk.name = "电池仓"
        rounded_rect(sk, bx0, by0, bx0 + BAT["w"], by0 + BAT["h"], 2.0)
        cut_all(sk, BAT["t"] * MM)

        # ========== 11. 导出 ==========
        # 导出到真源所在目录；脚本若被 Fusion 复制到 API\Scripts，也不会把产物丢在那
        src_dir = os.path.dirname(src) if os.path.isabs(src) and os.path.exists(src) \
            else os.path.dirname(os.path.abspath(__file__))
        out_dir = src_dir
        exported = []
        # 官方写法：用 design.exportManager 创建选项并 execute。
        # 旧版 XxxOptions.createOptions() + saveCopyAs() 在新版已失效。
        export_mgr = design.exportManager
        try:
            if P["export"].get("step", True):
                step_path = os.path.join(out_dir, "智能冰箱贴-外壳-RevG.step")
                opt = export_mgr.createSTEPExportOptions(step_path, root)
                export_mgr.execute(opt)
                exported.append("STEP")
        except Exception as e:
            exported.append("STEP 失败:%s" % e)
        try:
            if P["export"].get("stl", True):
                stl_path = os.path.join(out_dir, "智能冰箱贴-外壳-RevG.stl")
                # createSTLExportOptions 参数顺序为 (body, filename)，与 STEP 相反
                opt = export_mgr.createSTLExportOptions(shell, stl_path)
                opt.meshRefinement = \
                    adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
                export_mgr.execute(opt)
                exported.append("STL")
        except Exception as e:
            exported.append("STL 失败:%s" % e)

        ui.messageBox("模型生成完成（Rev.G）\n"
                      "外形 %.1f×%.1f×%.1f  R%.1f\n"
                      "参数源：%s\n"
                      "导出：%s" % (W, H, T, R, os.path.basename(src),
                                    "、".join(exported) if exported else "无"))
    except Exception:
        if ui:
            ui.messageBox("运行失败：\n{}".format(traceback.format_exc()))
