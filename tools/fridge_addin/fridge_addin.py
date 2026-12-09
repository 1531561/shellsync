# -*- coding: utf-8 -*-
"""Fusion 360 附加模块（Add-In）—— 智能冰箱贴外壳自动建模
参数与工程图 B/1 同源。启动后：打开/新建任何设计文档即自动生成模型，
并自动导出 STEP/STL 到本文件所在目录。已有模型则跳过，防重复。

配置一次：脚本和附加模块 → 附加模块页 → ➕ 选择本文件夹 → 运行 → 勾选“启动时运行”。
"""

import adsk.core
import adsk.fusion
import traceback
import math
import os

# ==================== 参数区（单位 mm） ====================
W, H, T = 122.0, 78.0, 10.0
BODY_R = 8.0
SCR_W, SCR_H = 84.8, 63.8
SCR_L, SCR_B = 8.0, 7.1
SCR_R = 3.0
SCR_POCKET = 2.0
KNOB_D, KNOB_OUT, KNOB_CY = 24.0, 3.0, 32.0
RING_D, RING_OUT = 28.0, 1.0
MAG_D, MAG_E, MAG_DEPTH = 12.0, 13.0, 2.1
SPK_D = 1.2
SPK_PITCH_X, SPK_PITCH_Y = 2.6, 2.4
SPK_MID_Y = 5.4
SPK_CX = SCR_L + SCR_W + (W - SCR_L - SCR_W) / 2.0
MIC_D = 0.8
MIC_XS = [55.0, 61.0, 67.0]
MIC_Z = T / 2.0
USB_W, USB_H, USB_CX = 9.0, 3.3, 61.0
EXPORT_STEP = True
EXPORT_STL = True

MM = 0.1
BUILT_FLAG = "机身外壳"   # 存在该实体则视为已生成，跳过

_handlers = []
_app = None
_ui = None


def _offset_plane(planes, base, off_cm):
    pi_ = planes.createInput()
    pi_.setByOffset(base, adsk.core.ValueInput.createByReal(off_cm))
    return planes.add(pi_)


def _pt(x, y, z=0.0):
    return adsk.core.Point3D.create(x, y, z)


def _rounded_rect(sk, x0, y0, x1, y1, r):
    mm = MM
    ln = sk.sketchCurves.sketchLines.addByTwoPoints
    arc = sk.sketchCurves.sketchArcs.addByCenterStartSweep
    ln(_pt((x0 + r) * mm, y0 * mm), _pt((x1 - r) * mm, y0 * mm))
    arc(_pt((x1 - r) * mm, (y0 + r) * mm), _pt((x1 - r) * mm, y0 * mm), math.pi / 2)
    ln(_pt(x1 * mm, (y0 + r) * mm), _pt(x1 * mm, (y1 - r) * mm))
    arc(_pt((x1 - r) * mm, (y1 - r) * mm), _pt(x1 * mm, (y1 - r) * mm), math.pi / 2)
    ln(_pt((x1 - r) * mm, y1 * mm), _pt((x0 + r) * mm, y1 * mm))
    arc(_pt((x0 + r) * mm, (y1 - r) * mm), _pt((x0 + r) * mm, y1 * mm), math.pi / 2)
    ln(_pt(x0 * mm, (y1 - r) * mm), _pt(x0 * mm, (y0 + r) * mm))
    arc(_pt((x0 + r) * mm, (y0 + r) * mm), _pt(x0 * mm, (y0 + r) * mm), math.pi / 2)


def _circle_at(sk, wx, wy, r_mm):
    sk.sketchCurves.sketchCircles.addByCenterRadius(_pt(wx * MM, wy * MM), r_mm * MM)


def _profile_all(sk):
    col = adsk.core.ObjectCollection.create()
    for i in range(sk.profiles.count):
        col.add(sk.profiles.item(i))
    return col


def _new_body_dir_robust(sk, extrudes, dist_cm, axis_idx, ref_cm, name):
    op = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
    for d in (dist_cm, -dist_cm):
        try:
            ei = extrudes.createInput(_profile_all(sk), op)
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
            continue
    return None


def _cut(sk, extrudes, dist_cm):
    ei = extrudes.createInput(_profile_all(sk),
                              adsk.fusion.FeatureOperations.CutFeatureOperation)
    ei.setDistanceExtent(False, adsk.core.ValueInput.createByReal(dist_cm))
    ei.isSolid = True
    extrudes.add(ei)


def _cut_through_all(sk, extrudes):
    ei = extrudes.createInput(_profile_all(sk),
                              adsk.fusion.FeatureOperations.CutFeatureOperation)
    ei.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
    ei.isSolid = True
    extrudes.add(ei)


def _world_to_sketch(sk, wx, wy, wz):
    # 最新版 Fusion 移除 modelToSketchTransform 属性，改用官方 modelToSketchSpace 方法
    p = _pt(wx * MM, wy * MM, wz * MM)
    return sk.modelToSketchSpace(p)


def build_model(design, silent=True):
    """在当前设计中生成模型。返回状态字符串。"""
    root = design.rootComponent
    # 防重复：已生成过则跳过
    for i in range(root.bRepBodies.count):
        if root.bRepBodies.item(i).name == BUILT_FLAG:
            return "已存在模型，跳过"
    app = adsk.core.Application.get()
    sketches = root.sketches
    planes = root.constructionPlanes
    extrudes = root.features.extrudeFeatures

    # 1. 机身
    sk = sketches.add(root.xYConstructionPlane)
    sk.name = "机身轮廓"
    _rounded_rect(sk, 0, 0, W, H, BODY_R)
    ei = extrudes.createInput(_profile_all(sk),
                              adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ei.setDistanceExtent(False, adsk.core.ValueInput.createByReal(T * MM))
    ei.isSolid = True
    shell = extrudes.add(ei).bodies.item(0)
    shell.name = BUILT_FLAG

    # 2. 屏幕开窗 + 墨水屏
    z_scr = (T - SCR_POCKET) * MM
    plane_scr = _offset_plane(planes, root.xYConstructionPlane, z_scr)
    sk = sketches.add(plane_scr)
    sk.name = "屏幕开窗"
    _rounded_rect(sk, SCR_L, SCR_B, SCR_L + SCR_W, SCR_B + SCR_H, SCR_R)
    _cut(sk, extrudes, SCR_POCKET * MM)
    sk = sketches.add(plane_scr)
    sk.name = "屏幕本体"
    _rounded_rect(sk, SCR_L, SCR_B, SCR_L + SCR_W, SCR_B + SCR_H, SCR_R)
    screen = _new_body_dir_robust(sk, extrudes, SCR_POCKET * MM, 2, z_scr, "墨水屏")
    if screen:
        try:
            lib = app.materialLibraries.itemByName("Fusion 360 Appearance Library")
            if lib:
                for ap in lib.appearances:
                    if "Matte (Black)" in ap.name or "黑色" in ap.name:
                        screen.appearance = ap
                        break
        except Exception:
            pass

    # 3. 旋钮 + LED 导光环
    plane_knob = _offset_plane(planes, root.yZConstructionPlane, W * MM)
    sk = sketches.add(plane_knob)
    sk.name = "旋钮"
    kc = _world_to_sketch(sk, W, KNOB_CY, MIC_Z)
    sk.sketchCurves.sketchCircles.addByCenterRadius(kc, (KNOB_D / 2) * MM)
    _new_body_dir_robust(sk, extrudes, KNOB_OUT * MM, 0, W * MM, "旋钮")
    sk = sketches.add(plane_knob)
    sk.name = "LED导光环"
    rc = _world_to_sketch(sk, W, KNOB_CY, MIC_Z)
    sk.sketchCurves.sketchCircles.addByCenterRadius(rc, (RING_D / 2) * MM)
    sk.sketchCurves.sketchCircles.addByCenterRadius(rc, (KNOB_D / 2) * MM)
    _new_body_dir_robust(sk, extrudes, RING_OUT * MM, 0, W * MM, "LED导光环")

    # 4. 磁铁沉孔
    sk = sketches.add(root.xYConstructionPlane)
    sk.name = "磁铁沉孔"
    for mx in (MAG_E, W - MAG_E):
        for my in (MAG_E, H - MAG_E):
            _circle_at(sk, mx, my, MAG_D / 2)
    _cut(sk, extrudes, MAG_DEPTH * MM)

    # 5. 扬声器孔阵 6+7+6
    sk = sketches.add(root.xYConstructionPlane)
    sk.name = "扬声器孔阵"
    for i in range(7):
        _circle_at(sk, SPK_CX + (i - 3.0) * SPK_PITCH_X, SPK_MID_Y, SPK_D / 2)
    for y_row in (SPK_MID_Y + SPK_PITCH_Y, SPK_MID_Y - SPK_PITCH_Y):
        for i in range(6):
            _circle_at(sk, SPK_CX + (i - 2.5) * SPK_PITCH_X, y_row, SPK_D / 2)
    _cut_through_all(sk, extrudes)

    # 6. USB-C 开口
    sk = sketches.add(root.xYConstructionPlane)
    sk.name = "USB-C开口"
    _rounded_rect(sk, USB_CX - USB_W / 2, 0, USB_CX + USB_W / 2, USB_H, 0.8)
    _cut_through_all(sk, extrudes)

    # 7. 顶部麦克风孔
    plane_mic = _offset_plane(planes, root.xZConstructionPlane, -H * MM)
    sk = sketches.add(plane_mic)
    sk.name = "麦克风孔"
    for mx in MIC_XS:
        p = _world_to_sketch(sk, mx, H, MIC_Z)
        sk.sketchCurves.sketchCircles.addByCenterRadius(p, (MIC_D / 2) * MM)
    ei = extrudes.createInput(_profile_all(sk),
                              adsk.fusion.FeatureOperations.CutFeatureOperation)
    ei.setDistanceExtent(True, adsk.core.ValueInput.createByReal(0.8))
    ei.isSolid = True
    extrudes.add(ei)

    # 8. 导出 STEP/STL
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        if EXPORT_STEP:
            opt = adsk.fusion.STEPExportOptions.createOptions(design.rootComponent)
            opt.fileName = os.path.join(script_dir, "智能冰箱贴-外壳.step")
            design.rootComponent.saveCopyAs(opt)
        if EXPORT_STL:
            opt = adsk.fusion.STLExportOptions.createOptions(shell)
            opt.fileName = os.path.join(script_dir, "智能冰箱贴-外壳.stl")
            opt.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
            design.rootComponent.saveCopyAs(opt)
    except Exception:
        pass

    return "模型生成完成"


class _DocOpenedHandler(adsk.core.ApplicationDocumentEventHandler):
    def notify(self, args):
        try:
            design = adsk.fusion.Design.cast(_app.activeProduct)
            if design:
                build_model(design, silent=True)
        except Exception:
            pass  # 自动模式下静默


def run(context):
    global _app, _ui, _handlers
    _app = adsk.core.Application.get()
    _ui = _app.userInterface
    try:
        # 启动即注册：文档打开事件
        on_doc = _DocOpenedHandler()
        _app.documentOpened.add(on_doc)
        _handlers.append(on_doc)

        design = adsk.fusion.Design.cast(_app.activeProduct)
        if design:
            msg = build_model(design, silent=False)
            _ui.messageBox("附加模块已启动，当前文档：{}\n（STEP/STL 已导出到脚本目录）".format(msg))
        else:
            _ui.messageBox("附加模块已启动并常驻。\n"
                           "打开或新建任意设计文档，将自动生成智能冰箱贴模型并导出 STEP/STL。\n"
                           "（已存在模型的文档会自动跳过，防重复）")
    except Exception:
        if _ui:
            _ui.messageBox("启动失败：\n{}".format(traceback.format_exc()))


def stop(context):
    try:
        for h in _handlers:
            _app.documentOpened.remove(h)
        _handlers.clear()
    except Exception:
        pass
