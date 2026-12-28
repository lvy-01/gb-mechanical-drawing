"""Checks for basic, nominal mechanical drawings, not measured part acceptance."""

import math
import re

from ..fields import flag, label, number, obj, records
from .rules import LINE_WIDTHS, tolerance

PROJECT = "个人机械图配置"
CONSISTENCY = "工程一致性"


def check_mechanical(data, report, personal):
    scale = label(data["scale"], "scale")
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?):([0-9]+(?:\.[0-9]+)?)", scale)
    if not match:
        raise ValueError("scale 需写为数字:数字，例如 1:2")
    a, b = (number(float(s), "scale") for s in match.groups())
    if min(a, b) != 1:
        report.warn("MECH.SCALE", "scale", "请按原值、放大 n:1 或缩小 1:n 的形式复核", "GB/T 14690-1993")
    else:
        ratio = max(a, b)
        base = ratio / (10 ** math.floor(math.log10(ratio)))
        allowed = (1, 2, 2.5, 4, 5) if a > b else (1, 1.5, 2, 2.5, 3, 4, 5, 6)
        if not any(math.isclose(base, x) for x in allowed):
            report.warn("MECH.SCALE", "scale", "非常用比例，请复核选用依据", "GB/T 14690-1993")

    projection = label(data["projection"], "projection")
    if projection not in ("first", "third"):
        raise ValueError("projection 仅支持 first 或 third 的正投影主视图组")
    widths = obj(data["line_widths_mm"], "line_widths_mm", ("thin", "thick"))
    thin = number(widths["thin"], "line_widths_mm.thin")
    thick = number(widths["thick"], "line_widths_mm.thick")
    if thin not in LINE_WIDTHS or thick not in LINE_WIDTHS:
        report.warn("LINE.SERIES", "line_widths_mm", "线宽不在常用系列中，检查纸面值", "GB/T 4457.4-2002")
    if not math.isclose(2 * thin, thick, rel_tol=0.04):
        report.error("LINE.RATIO", "line_widths_mm", "普通机械图粗线应约为细线的两倍", "GB/T 4457.4-2002")
    if "font" in data:
        label(data["font"], "font")
    if personal:
        for field, target in (
            ("scale", "1:1"),
            ("projection", "first"),
            ("line_widths_mm", {"thin": 0.25, "thick": 0.5}),
            ("font", "HYSWLongFangSong"),
        ):
            if data.get(field) != target:
                report.warn("PROFILE." + field.upper(), field, f"本配置期望 {target}", PROJECT)

    if "views" in data:
        check_views(data, report)
    else:
        report.manual("VIEW.POSITION", "views", "未提供基本视图中心，请核实投影方向与位置", "GB/T 14692-2008")
    check_dimensions(data, report, personal)
    if "holes" in data:
        check_holes(data, report)
    report.manual(
        "MECH.DESIGN", "dimensions", "由原始资料核对基准、尺寸链、特征数量、剖切及公差适用性", "需原图或模型"
    )


def check_views(data, report):
    # Only unrotated, unshifted basic views, paper origin at bottom left.
    positions = {}
    sheet = data["sheet"]
    margins = sheet["margins_mm"]
    for path, view in records(data, "views", ("x_mm", "y_mm"), (), report):
        name = view["id"]
        if name not in ("front", "top", "bottom", "left", "right"):
            raise ValueError(f"{path}.id 仅支持 front/top/bottom/left/right")
        positions[name] = (
            number(view["x_mm"], path + ".x_mm", positive=False),
            number(view["y_mm"], path + ".y_mm", positive=False),
        )
        u, v = positions[name]
        if not (
            margins["left"] < u < sheet["width_mm"] - margins["right"]
            and margins["bottom"] < v < sheet["height_mm"] - margins["top"]
        ):
            report.error("VIEW.BOUNDS", path, "基本视图中心不在声明的图框内", CONSISTENCY)
    if "front" not in positions:
        raise ValueError("views 中需要 front 作为比较基准")
    x, y = positions["front"]
    p = 1 if data["projection"] == "first" else -1
    for name, (u, v) in positions.items():
        offset = {
            "front": 1,
            "top": (y - v) * p,
            "bottom": (v - y) * p,
            "left": (u - x) * p,
            "right": (x - u) * p,
        }[name]
        if offset <= 0:
            report.error(
                "VIEW.POSITION",
                f"views.{name}",
                "基本视图与所声明投影法的相对位置不符，检查纸面坐标方向",
                "GB/T 14692-2008",
            )


def check_dimensions(data, report, personal):
    for path, dim in records(
        data, "dimensions", ("value_mm",), ("shown", "measured_mm", "native", "general"), report
    ):
        value = number(dim["value_mm"], path + ".value_mm")
        if "measured_mm" in dim:
            measured = number(dim["measured_mm"], path + ".measured_mm")
            if not math.isclose(value, measured, rel_tol=0, abs_tol=1e-6):
                report.error(
                    "DIM.MEASURE",
                    path,
                    f"设计标称 {value} 与模型回读 {measured} mm 不一致，检查比例或文字覆盖",
                    CONSISTENCY,
                )
        else:
            report.manual("DIM.MEASURE", path, "缺少模型回读，核对测量点与源几何", CONSISTENCY)
        if "shown" in dim:
            shown = label(dim["shown"], path + ".shown")
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", shown):
                raise ValueError(f"{path}.shown 仅填普通尺寸主数值字符串，去掉前后缀和公差")
            if float(shown) != value:
                report.error(
                    "DIM.DISPLAY",
                    path + ".shown",
                    f"显示值 {shown} 改变设计标称值 {value}，核对舍入或覆盖",
                    CONSISTENCY,
                )
            elif personal and not re.fullmatch(r"[0-9]+\.[0-9]", shown):
                report.warn(
                    "PROFILE.DECIMAL",
                    path + ".shown",
                    "普通尺寸保留一位小数（含尾零），不可损失精度",
                    PROJECT,
                )
        else:
            report.manual("DIM.DISPLAY", path, "未提供主数值显示文本，核对精度和覆盖", CONSISTENCY)
        if "native" in dim:
            flag(dim["native"], path + ".native")
        if personal and not dim.get("native"):
            report.warn("PROFILE.NATIVE", path, "需要原生可编辑尺寸实体的证据", PROJECT)
        if "general" in dim:
            spec = obj(dim["general"], path + ".general", ("kind", "grade", "plus_minus_mm"))
            kind = label(spec["kind"], path + ".general.kind")
            grade = label(spec["grade"], path + ".general.grade")
            if kind not in ("linear", "edge") or grade not in ("f", "m", "c", "v"):
                raise ValueError(f"{path}.general 仅支持 linear/edge 与 f/m/c/v")
            deviation = number(spec["plus_minus_mm"], path + ".general.plus_minus_mm")
            try:
                expected = tolerance(kind, grade, value)["plus_minus_mm"]
            except ValueError as exc:
                report.error("DIM.RANGE", path + ".general", str(exc), "GB/T 1804-2000")
            else:
                if expected != deviation:
                    report.error(
                        "DIM.TOLERANCE",
                        path + ".general",
                        f"{value} mm 按 {kind} {grade} 取 ±{expected} mm",
                        "GB/T 1804-2000",
                    )
    report.facts["dimensions"] = len(data["dimensions"])


def check_holes(data, report):
    for path, hole in records(
        data,
        "holes",
        ("count", "through", "source"),
        ("thread", "diameter_mm", "depth_mm", "thread_depth_mm"),
        report,
    ):
        label(hole["source"], path + ".source")
        if type(hole["count"]) is not int or hole["count"] <= 0:
            raise ValueError(path + ".count 应为正整数")
        through = flag(hole["through"], path + ".through")
        threaded = "thread" in hole
        if threaded:
            label(hole["thread"], path + ".thread")
        if "diameter_mm" not in hole and not threaded:
            report.error("HOLE.SPEC", path, "缺少孔径或螺纹规格", CONSISTENCY)
        for field in ("diameter_mm", "depth_mm", "thread_depth_mm"):
            if field in hole:
                number(hole[field], path + "." + field)
        if not through and "depth_mm" not in hole:
            report.error("HOLE.DEPTH", path, "盲孔缺少底孔深度", CONSISTENCY)
        if not through and threaded and "thread_depth_mm" not in hole:
            report.error("HOLE.THREAD_DEPTH", path, "盲螺孔缺少有效牙深", CONSISTENCY)
        if "thread_depth_mm" in hole:
            if not threaded:
                report.error("HOLE.THREAD", path, "标有牙深但缺少螺纹规格", CONSISTENCY)
            elif "depth_mm" in hole and hole["thread_depth_mm"] >= hole["depth_mm"]:
                report.warn(
                    "HOLE.ALLOWANCE",
                    path,
                    "有效牙深达到或超过底孔深度，核实钻尖、丝锥余量与深度定义",
                    CONSISTENCY,
                )
