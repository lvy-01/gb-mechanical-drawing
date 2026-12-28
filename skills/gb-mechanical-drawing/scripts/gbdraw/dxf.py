"""Read-only extraction and limited consistency checks for mechanical DXF files."""

import re
from collections import Counter, deque
from math import isclose, isfinite
from pathlib import Path

from .cn_gb.rules import LINE_WIDTHS

_PROJECT = "个人机械制图配置"
_CONSISTENCY = "工程一致性"
_LENGTH_TYPES = {0, 1, 3, 4}
_DIMENSION_TYPES = {
    0: "linear",
    1: "aligned",
    2: "angular_2line",
    3: "diameter",
    4: "radius",
    5: "angular_3point",
    6: "ordinate",
    8: "arc_length",
}
_REQUIRED_POINTS = {
    0: ("defpoint2", "defpoint3"),
    1: ("defpoint2", "defpoint3"),
    2: ("defpoint2", "defpoint3", "defpoint4", "defpoint"),
    3: ("defpoint", "defpoint4"),
    4: ("defpoint", "defpoint4"),
    5: ("defpoint4", "defpoint2", "defpoint3"),
    6: ("defpoint", "defpoint2"),
}
_STYLE_KEYS = (
    "dimdec",
    "dimzin",
    "dimdsep",
    "dimlfac",
    "dimlunit",
    "dimrnd",
    "dimpost",
    "dimalt",
    "dimtol",
    "dimlim",
    "dimtxt",
    "dimscale",
    "dimtxsty",
    "dimlwd",
    "dimlwe",
)
_R12_UNAVAILABLE = {
    "dimdec",
    "dimdsep",
    "dimlunit",
    "dimtxsty",
    "dimlwd",
    "dimlwe",
}
_PERSONAL_STYLE = {
    "dimdec": 1,
    "dimzin": 0,
    "dimdsep": 46,
    "dimlfac": 1.0,
    "dimlunit": 2,
}
_TEXT_TYPES = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}
_CURVE_TYPES = {"LINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"}
_GB_LINEWEIGHT_CODES = {round(width * 100) for width in LINE_WIDTHS}
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$")
_INLINE_FONT = re.compile(r"\\[fF]([^|;]+)(?:\|[^;]*)?;")


def _finite(value):
    return isinstance(value, (int, float)) and isfinite(value)


def _json_number(value):
    return value if _finite(value) else None


def _scalar_attributes(namespace, names):
    result = {}
    for name in names:
        if namespace.is_supported(name) and namespace.hasattr(name):
            value = getattr(namespace, name)
            result[name] = _json_number(value) if isinstance(value, (int, float)) else value
    return result


def _text(entity):
    return entity.text if entity.dxftype() == "MTEXT" else entity.dxf.text


def _personal_font(label):
    basename = re.split(r"[/\\]", label)[-1].casefold()
    basename = re.sub(r"\.(ttf|otf|ttc|shx)$", "", basename)
    return basename in {"hyswlongfangsong", "汉仪长仿宋", "汉仪长仿宋体"}


def _is_ordinary(fact):
    style = fact["effective_style"]
    return (
        fact["type_number"] in _LENGTH_TYPES
        and fact["text_mode"] == "automatic"
        and style.get("dimpost") in (None, "", "<>")
        and all(style.get(key) == 0 for key in ("dimalt", "dimtol", "dimlim"))
    )


def _style_values(entity, dxf_version):
    override = entity.override()
    result = {}
    for key in _STYLE_KEYS:
        if dxf_version == "AC1009" and key in _R12_UNAVAILABLE:
            result[key] = None
            continue
        default = override.dimstyle.dxf.get_default(key)
        value = override.get(key, default)
        if isinstance(value, (int, float)):
            value = _json_number(value)
        result[key] = value
    return result


def _dimension_fact(entity, scope, path, doc, report, personal, dxf_error):
    # Some DXF versions encode ARC_DIMENSION with the same group 70 bits
    # as an angular 3-point dimension. The entity class identifies arc length.
    dimtype = 8 if entity.dxftype() == "ARC_DIMENSION" else entity.dimtype
    text = entity.dxf.get("text", "")
    if not text or text == "<>":
        text_mode = "automatic"
    elif not text.strip():
        text_mode = "suppressed"
    elif "<>" in text:
        text_mode = "automatic_with_affix"
    else:
        text_mode = "static_override"
    fact = {
        "path": path,
        "scope": scope,
        "layer": entity.dxf.layer,
        "type": _DIMENSION_TYPES.get(dimtype, "unsupported"),
        "type_number": dimtype,
        "style": entity.dxf.dimstyle,
        "effective_style": {},
        "text": text,
        "text_mode": text_mode,
        "measurement": None,
        "measurement_unit": None,
        "cached_measurement": _json_number(entity.dxf.get("actual_measurement")),
        "geometry_block": entity.dxf.get("geometry"),
        "geometry_texts": [],
    }

    try:
        fact["effective_style"] = _style_values(entity, doc.dxfversion)
    except (dxf_error, ValueError):
        report.error("DXF.DIMSTYLE", path, "无法解析标注引用的尺寸样式及实体覆盖值。", _CONSISTENCY)

    try:
        required = _REQUIRED_POINTS.get(dimtype)
        if required is None or any(not entity.dxf.hasattr(key) for key in required):
            raise ValueError("unsupported dimension or missing definition points")
        measurement = entity.get_measurement()
        if _finite(measurement):
            fact["measurement"] = measurement
            fact["measurement_unit"] = "degree" if dimtype in {2, 5} else "drawing_unit"
        elif dimtype == 6 and all(_finite(value) for value in measurement):
            fact["measurement"] = list(measurement)
            fact["measurement_unit"] = "drawing_unit_vector"
        else:
            raise ValueError("non-finite measurement")
    except (dxf_error, ArithmeticError, ValueError, TypeError, AttributeError):
        report.manual("DXF.MEASUREMENT", path, "无法由定义点重算此尺寸，需在原 CAD 中测量。", _CONSISTENCY)

    geometry = entity.get_geometry_block()
    if geometry is None:
        report.warn(
            "DXF.DIM_GEOMETRY", path, "尺寸缺少可读取的图形块，目标 CAD 可能无法直接显示标注。", _CONSISTENCY
        )
    else:
        fact["geometry_texts"] = [_text(item) for item in geometry if item.dxftype() in _TEXT_TYPES]

    if text_mode == "suppressed":
        report.warn(
            "DXF.DIM_SUPPRESSED", path, "尺寸文字被空白覆盖隐藏，核对是否仍表达了完整尺寸。", _CONSISTENCY
        )
    elif text_mode == "static_override":
        report.warn(
            "DXF.DIM_OVERRIDE",
            path,
            f"尺寸有固定文字覆盖 {text!r}，核对是否与真实几何及公差一致。",
            "GB/T 4458.4-2003 / 工程一致性",
        )
        if _numeric_text_disagrees(fact, doc, text):
            report.warn(
                "DXF.DIM_NUMERIC_OVERRIDE",
                path,
                f"固定文字 {text!r} 超出定义点测量值 {fact['measurement']:g} mm 按文字小数位的舍入范围。",
                _CONSISTENCY,
            )
    elif text_mode == "automatic" and len(fact["geometry_texts"]) == 1:
        rendered = fact["geometry_texts"][0]
        if _numeric_text_disagrees(fact, doc, rendered):
            report.warn(
                "DXF.DIM_GRAPHICS_CACHE",
                path,
                f"自动尺寸图形块文字 {rendered!r} 与当前定义点测量值 {fact['measurement']:g} mm 不一致，需重生成并重测。",
                _CONSISTENCY,
            )

    raw = fact["measurement"]
    cached = fact["cached_measurement"]
    style = fact["effective_style"]
    if (
        scope == "modelspace"
        and dimtype in _LENGTH_TYPES
        and _finite(raw)
        and _finite(cached)
        and style.get("dimlfac") == 1
        and not isclose(raw, cached, rel_tol=1e-9, abs_tol=1e-8)
    ):
        report.warn(
            "DXF.DIM_CACHE",
            path,
            f"定义点重算值 {raw:g} 与 DXF 缓存测量值 {cached:g} 不同，请重生成并重测。",
            _CONSISTENCY,
        )

    if personal and scope == "modelspace" and _is_ordinary(fact):
        for key, expected in _PERSONAL_STYLE.items():
            value = style.get(key)
            if value is None:
                report.manual("DXF.PERSONAL_STYLE", path, f"{key.upper()} 无可核数值。", _PROJECT)
            elif value != expected:
                report.warn(
                    "DXF.PERSONAL_STYLE",
                    path,
                    f"{key.upper()}={value}，个人普通尺寸设置为 {expected}；高精度或特殊表达可另有要求。",
                    _PROJECT,
                )

    return fact


def _numeric_text_disagrees(fact, doc, text):
    """Whether an unadorned modelspace number disagrees with a simple 1:1 mm dimension."""
    style = fact["effective_style"]
    raw = fact["measurement"]
    text = text.strip()
    if (
        doc.header.get("$INSUNITS") != 4
        or fact["scope"] != "modelspace"
        or fact["type_number"] not in _LENGTH_TYPES
        or not _NUMBER.fullmatch(text)
        or not _finite(raw)
        or style.get("dimlfac") != 1
        or style.get("dimlunit") != 2
        or style.get("dimrnd") != 0
        or style.get("dimpost") not in (None, "", "<>")
        or any(style.get(key) != 0 for key in ("dimalt", "dimtol", "dimlim"))
    ):
        return False
    number = float(text.replace(",", "."))
    if not isfinite(number):
        return False
    decimal_digits = len(re.split(r"[.,]", text)[-1]) if re.search(r"[.,]", text) else 0
    rounding_allowance = 0.5 * 10 ** (-decimal_digits)
    return abs(raw - number) > rounding_allowance + max(abs(raw) * 1e-12, 1e-12)


def inspect_dxf(path: Path, report, personal: bool = False) -> None:
    """Inspect an input file without writing it or dereferencing external links."""
    try:
        import ezdxf
        from ezdxf.lldxf.const import DXFError
        from ezdxf.units import unit_name
    except ImportError as exc:
        raise ValueError("DXF 检查需要可选依赖 ezdxf（推荐在独立环境安装 ezdxf>=1.4,<2）。") from exc

    try:
        doc = ezdxf.readfile(path)
    except (OSError, UnicodeError, DXFError, ValueError, TypeError, IndexError) as exc:
        raise ValueError(f"无法读取 DXF 文件 {path}: {exc}") from exc
    try:
        _inspect_document(doc, path, report, personal, DXFError, unit_name)
    except DXFError as exc:
        raise ValueError(f"无法解析 DXF 文件 {path} 的实体或表记录: {exc}") from exc


def _inspect_document(doc, path, report, personal, dxf_error, unit_name):
    units = doc.header.get("$INSUNITS")
    facts = {
        "version": doc.dxfversion,
        "insunits": units,
        "unit_name": unit_name(units) if isinstance(units, int) and 0 <= units <= 24 else None,
        "dimassoc_header": doc.header.get("$DIMASSOC"),
        "layouts": [],
        "layers": [],
        "blocks": [],
        "used_blocks": [],
        "frame_references": [],
        "fonts": [],
        "inline_fonts": [],
        "dimensions": [],
        "dimensional_constraints": 0,
        "entity_types": {},
    }
    report.facts["dxf"] = facts

    if not units:
        report.manual(
            "DXF.UNIT",
            "$INSUNITS",
            "模型单位未声明（或旧版 DXF 不支持此项），应对照实物尺寸验证换算。",
            _CONSISTENCY,
        )
    elif units != 4:
        report.warn(
            "DXF.UNIT",
            "$INSUNITS",
            f"模型单位代码 {units}（{facts['unit_name'] or '未知'}），需验证图样上的毫米尺寸、比例和转换。",
            _PROJECT if personal else _CONSISTENCY,
        )

    layers = {}
    layer_uses = Counter()
    lineweight_uses = Counter()
    nonstandard_widths = {}
    for layer in doc.layers:
        entry = {
            "name": layer.dxf.name,
            "linetype": layer.dxf.linetype,
            "lineweight_code": layer.dxf.lineweight,
            "lineweight_mm": layer.dxf.lineweight / 100 if layer.dxf.lineweight >= 0 else None,
            "plot": layer.dxf.plot,
            "off": layer.is_off(),
            "frozen": layer.is_frozen(),
        }
        layers[entry["name"].casefold()] = entry
        facts["layers"].append(entry)

    styles = {}
    style_uses = Counter()
    inline_fonts = Counter()
    for style in doc.styles:
        family, _, _ = style.get_extended_font_data()
        styles[style.dxf.name.casefold()] = {
            "style": style.dxf.name,
            "font": style.dxf.font,
            "bigfont": style.dxf.bigfont,
            "family": family,
        }

    def use_style(name, entity_path):
        key = name.casefold()
        style_uses[key] += 1
        if key not in styles:
            report.error("DXF.TEXTSTYLE", entity_path, f"引用了无法解析的文字样式 {name!r}。", _CONSISTENCY)

    def inspect_text(entity, entity_path):
        use_style(entity.dxf.style, entity_path)
        if entity.dxftype() == "MTEXT":
            inline_fonts.update(_INLINE_FONT.findall(entity.text))

    facts["blocks"] = [
        {"name": block.name, "units": block.units, "xref": block.block.is_xref} for block in doc.blocks
    ]
    pending = deque()
    for layout in doc.layouts:
        scope = "modelspace" if layout.is_modelspace else "paperspace"
        entity_count = len(layout)
        entry = {
            "name": layout.name,
            "scope": scope,
            "entity_count": entity_count,
            "viewport_count": len(layout.query("VIEWPORT")),
        }
        if not layout.is_modelspace:
            entry["layout_units"] = layout.units
            entry["paper_settings"] = _scalar_attributes(
                layout.dxf_layout.dxf,
                (
                    "paper_width",
                    "paper_height",
                    "paper_size",
                    "plot_paper_units",
                    "plot_rotation",
                    "left_margin",
                    "right_margin",
                    "top_margin",
                    "bottom_margin",
                    "scale_numerator",
                    "scale_denominator",
                    "standard_scale_type",
                    "plot_layout_flags",
                    "current_style_sheet",
                ),
            )
        facts["layouts"].append(entry)
        pending.append((layout, scope, f"layout/{layout.name}"))

    used_blocks = set()
    entity_types = Counter()
    while pending:
        container, scope, prefix = pending.popleft()
        for entity in container:
            kind = entity.dxftype()
            entity_types[kind] += 1
            entity_path = f"{prefix}/{kind}#{entity.dxf.handle}"
            if not entity.dxf.is_supported("layer"):
                continue
            layer_name = entity.dxf.layer.casefold()
            layer_uses[layer_name] += 1
            if layer_name not in layers:
                report.warn("DXF.LAYER", entity_path, f"图层 {entity.dxf.layer!r} 无可读定义。", _CONSISTENCY)
            # BYLAYER on block layer 0 and BYBLOCK need INSERT context.
            if entity.dxf.is_supported("lineweight"):
                code = entity.dxf.lineweight
                if code == -1 and not (scope == "block_definition" and layer_name == "0"):
                    code = layers.get(layer_name, {}).get("lineweight_code", -1)
                lineweight_uses[str(code)] += 1
                layer = layers.get(layer_name)
                if (
                    kind in _CURVE_TYPES
                    and scope != "block_definition"
                    and code >= 0
                    and code not in _GB_LINEWEIGHT_CODES
                    and layer is not None
                    and layer["plot"]
                    and not layer["off"]
                    and not layer["frozen"]
                    and not entity.dxf.get("invisible", 0)
                ):
                    nonstandard_widths.setdefault(code, entity_path)

            if kind in _TEXT_TYPES:
                inspect_text(entity, entity_path)
            elif kind == "INSERT":
                for attrib in entity.attribs:
                    inspect_text(attrib, f"{entity_path}/ATTRIB#{attrib.dxf.handle}")
                block_name = entity.dxf.name
                block_key = block_name.casefold()
                if block_key in {"gb_a3", "gb_title"}:
                    facts["frame_references"].append(
                        {
                            "path": entity_path,
                            "scope": scope,
                            "name": block_name,
                            "insert": [_json_number(value) for value in entity.dxf.insert],
                            "scale": [
                                _json_number(value)
                                for value in (
                                    entity.dxf.xscale,
                                    entity.dxf.yscale,
                                    entity.dxf.zscale,
                                )
                            ],
                            "rotation": _json_number(entity.dxf.rotation),
                        }
                    )
                if block_key in used_blocks:
                    continue
                used_blocks.add(block_key)
                block = doc.blocks.get(block_name)
                if block is None:
                    report.error(
                        "DXF.BLOCK", entity_path, f"引用的图块 {block_name!r} 不存在。", _CONSISTENCY
                    )
                elif block.block.is_xref or block.block.is_xref_overlay:
                    report.manual(
                        "DXF.XREF",
                        entity_path,
                        f"外部参照 {block_name!r} 需本地经授权单独检查。",
                        _CONSISTENCY,
                    )
                else:
                    pending.append((block, "block_definition", f"block/{block.name}"))

            elif kind in {"DIMENSION", "ARC_DIMENSION"}:
                if entity.is_dimensional_constraint:
                    facts["dimensional_constraints"] += 1
                    continue
                fact = _dimension_fact(entity, scope, entity_path, doc, report, personal, dxf_error)
                facts["dimensions"].append(fact)
                dim_text_style = fact["effective_style"].get("dimtxsty")
                if dim_text_style:
                    use_style(dim_text_style, entity_path)
                geometry = entity.get_geometry_block()
                if geometry is not None:
                    for item in geometry:
                        if item.dxftype() in _TEXT_TYPES:
                            inspect_text(item, f"{entity_path}/graphics/{item.dxftype()}#{item.dxf.handle}")

    facts["entity_types"] = dict(entity_types)
    facts["used_blocks"] = sorted(used_blocks)
    facts["native_dimension_count"] = len(facts["dimensions"])
    facts["lineweight_code_counts"] = dict(lineweight_uses)
    for entry in facts["layers"]:
        entry["use_count"] = layer_uses[entry["name"].casefold()]
    facts["fonts"] = [{**entry, "use_count": style_uses[key]} for key, entry in styles.items()]
    facts["inline_fonts"] = [{"font": name, "count": count} for name, count in sorted(inline_fonts.items())]

    if not facts["dimensions"]:
        report.manual(
            "DXF.NO_DIMENSIONS",
            str(path),
            "未找到可编辑尺寸实体；若是加工图，核实是否已炸开为文字及线条，或当前文件仅是几何底图。",
            _CONSISTENCY,
        )

    for code, example_path in sorted(nonstandard_widths.items()):
        report.warn(
            "DXF.LINEWEIGHT_SERIES",
            example_path,
            f"可出图的直接曲线实体线宽代码 {code}（{code / 100:g} mm）不在机械图常用公称线宽系列内，请核对最终出图及用途。",
            "GB/T 17450-1998 / GB/T 4457.4-2002",
        )

    if personal:
        for key, count in sorted(style_uses.items()):
            if key not in styles:
                continue
            font = styles[key]
            if not any(_personal_font(font[field]) for field in ("font", "family", "bigfont")):
                report.warn(
                    "DXF.PERSONAL_FONT",
                    font["style"],
                    f"{count} 个引用采用字体 {font['font']!r}（字体族 {font['family']!r}），与个人长仿宋配置需比对。",
                    _PROJECT,
                )
        for font_name in inline_fonts:
            if not _personal_font(font_name):
                report.warn("DXF.PERSONAL_FONT", font_name, "MTEXT 内联字体需比对个人长仿宋配置。", _PROJECT)
        other_codes = sorted(
            int(code) for code in lineweight_uses if int(code) >= 0 and int(code) not in {25, 50}
        )
        if other_codes:
            report.warn(
                "DXF.PERSONAL_LINEWEIGHT",
                "entities",
                f"发现个人 0.25/0.50 mm 之外的显式线宽代码 {other_codes}，应按图线用途核对。",
                _PROJECT,
            )
        if not {"gb_a3", "gb_title"}.issubset(used_blocks):
            report.manual(
                "DXF.PERSONAL_FRAME",
                "blocks",
                "未同时发现个人 GB_A3、GB_TITLE 图块引用，检查是否使用了其他模板或已炸开图框。",
                _PROJECT,
            )

    if facts["dimensions"]:
        report.manual(
            "DXF.DIMENSION_SCOPE",
            str(path),
            "定义点计算值未证明标注关联到真实特征，块定义中的值尚未应用 INSERT 变换，纸空间值尚未应用视口关系；逐项对照原几何、公差和原生 CAD。",
            "GB/T 4458.4-2003 / 工程一致性",
        )
    report.manual(
        "DXF.PLOT_REVIEW",
        str(path),
        "字体替换、字高、粗细用途、线型、图幅边距、标题栏、投影、布局遮挡及 CTB/STB/视口最终打印效果需查看整图和原生打印预览。",
        "GB/T 14689-2008 / GB/T 14691-1993 / GB/T 4457.4-2002",
    )
