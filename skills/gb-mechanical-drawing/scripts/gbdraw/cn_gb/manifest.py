"""Drawing dispatch and common CN/GB paper checks."""

from pathlib import Path

from ..fields import flag, label, load_json, number, obj
from . import SYSTEM
from .electrical import check_electrical
from .mechanical import check_mechanical
from .rules import LETTER_HEIGHTS, PAPER, sheet_spec


def inspect_manifest(path: Path, report, personal=False):
    data = load_json(path)
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("需要 version 为整数 1 的制图清单，参见 examples/")
    if data.get("system") != SYSTEM:
        raise ValueError(f"清单 system 应明确为 {SYSTEM}，不能跨标准体系校验")
    common = ("version", "system", "kind", "title", "sheet")
    optional = ("han_height_mm",)
    if data.get("kind") == "mechanical":
        obj(
            data,
            "$",
            (*common, "scale", "projection", "line_widths_mm", "dimensions"),
            (*optional, "font", "views", "holes"),
        )
    elif data.get("kind") == "electrical":
        if personal:
            raise ValueError("--personal 仅针对个人机械图配置")
        obj(data, "$", (*common, "pages", "devices", "wires"), (*optional, "ports"))
    else:
        raise ValueError("kind 需为 mechanical 或 electrical")
    report.facts["kind"] = data["kind"]
    title = obj(data["title"], "title", ("name", "number", "revision"))
    for key, value in title.items():
        label(value, "title." + key)
    report.facts["title"] = title
    check_sheet(data["sheet"], report)
    if "han_height_mm" in data:
        h = number(data["han_height_mm"], "han_height_mm")
        if h < 3.5:
            report.error(
                "FONT.HAN_HEIGHT", "han_height_mm", "普通汉字标称字高应至少为 3.5 mm", "GB/T 14691-1993"
            )
        elif h not in LETTER_HEIGHTS:
            report.warn(
                "FONT.SERIES", "han_height_mm", "非常用字高，核实放大系列或项目依据", "GB/T 14691-1993"
            )
    if data["kind"] == "mechanical":
        check_mechanical(data, report, personal)
    else:
        check_electrical(data, report)
    report.manual(
        "SHEET.PLOT", "sheet", "对照原生打印预览复核图框、标题栏、字体、裁切和遮挡", "清单不含渲染证据"
    )
    return data


def check_sheet(sheet, report):
    basis = "GB/T 14689-2008"
    obj(sheet, "sheet", ("size", "width_mm", "height_mm", "binding", "margins_mm"))
    size = label(sheet["size"], "sheet.size")
    width = number(sheet["width_mm"], "sheet.width_mm")
    height = number(sheet["height_mm"], "sheet.height_mm")
    binding = flag(sheet["binding"], "sheet.binding")
    margins = obj(sheet["margins_mm"], "sheet.margins_mm", ("left", "top", "right", "bottom"))
    for side, value in margins.items():
        number(value, "sheet.margins_mm." + side, positive=False)
    if size not in PAPER:
        raise ValueError("只支持 A0～A4 基本幅面，其他幅面按 common.md 单独复核")
    expected = sheet_spec(size, height > width, binding)
    report.facts["expected_sheet"] = expected
    if (width, height) != (expected["width_mm"], expected["height_mm"]):
        report.error(
            "SHEET.SIZE",
            "sheet",
            f"{size} 标称幅面应为 {expected['width_mm']} × {expected['height_mm']} mm",
            basis,
        )
    for side, target in expected["margins_mm"].items():
        if margins[side] != target:
            report.error(
                "SHEET.MARGIN",
                "sheet.margins_mm." + side,
                f"当前 {margins[side]} mm，按所选图框应为 {target} mm",
                basis,
            )
