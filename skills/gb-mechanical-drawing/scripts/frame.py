#!/usr/bin/env python3
"""Generate nominal sheet data and, optionally, a plain editable TechDraw SVG."""

import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

sys.dont_write_bytecode = True
from gbdraw import configure_console
from gbdraw.cn_gb.rules import PAPER, sheet_spec

FREECAD_NS = "http://www.freecad.org/wiki/index.php?title=Svg_Namespace"


def template(sheet, projection=None):
    w, h, m = sheet["width_mm"], sheet["height_mm"], sheet["margins_mm"]
    x, y, right, bottom = m["left"], m["top"], w - m["right"], h - m["bottom"]
    root = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "xmlns:freecad": FREECAD_NS,
            "width": f"{w}mm",
            "height": f"{h}mm",
            "viewBox": f"0 0 {w} {h}",
            "version": "1.1",
        },
    )
    frame = ET.SubElement(
        root, "g", {"id": "frame", "stroke": "black", "stroke-width": "0.5", "fill": "none"}
    )
    ET.SubElement(frame, "rect", x=str(x), y=str(y), width=str(right - x), height=str(bottom - y))
    # Four centre marks on the sheet, not the offset centre of a bound frame.
    tx, ty = right - 180, bottom - 56
    # GB/T 14689-2008 §6.1. Do not run a mark through the title block.
    south = bottom if tx <= w / 2 <= right else bottom - 5
    ET.SubElement(
        frame,
        "path",
        d=(
            f"M {w / 2} 0 V {y + 5} M {w / 2} {h} V {south} M 0 {h / 2} H {x + 5} M {w} {h / 2} H {right - 5}"
        ),
    )
    # Original, compact project layout. Absolute coordinates let TechDraw edit text
    # without relying on parent transforms. Leave approval fields unsigned.
    ET.SubElement(frame, "path", d=f"M {tx} {bottom} V {ty} H {right}")
    cells = ET.SubElement(
        root, "g", {"id": "grid", "stroke": "black", "stroke-width": "0.25", "fill": "none"}
    )
    for dy in (13, 26, 36, 46):
        ET.SubElement(cells, "path", d=f"M {tx} {ty + dy} h 180")
    for dx in (100, 145):
        ET.SubElement(cells, "path", d=f"M {tx + dx} {ty} v 46")
    for dx in (45, 90, 135):
        ET.SubElement(cells, "path", d=f"M {tx + dx} {ty + 46} v 10")

    def text(dx, dy, value, key=None):
        props = {
            "x": str(tx + dx),
            "y": str(ty + dy),
            "font-size": "4",
            "font-family": "Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif",
        }
        if key:
            props["freecad:editable"] = key
            props["id"] = key
        ET.SubElement(ET.SubElement(root, "text", props), "tspan").text = value

    # FreeCAD populates editable text from the tspan directly.
    for dx, dy, caption, key in [
        (3, 9, "图名", "Title"),
        (103, 9, "比例", "Scale"),
        (148, 9, "幅面", None),
        (3, 22, "图号", "Number"),
        (103, 22, "版次", "Revision"),
        (148, 22, "页次", "Sheet"),
        (3, 33, "项目", "Project"),
        (103, 33, "类型", "Type"),
        (148, 33, "单位", "Unit"),
        (3, 43, "材料", "Material"),
        (103, 43, "质量", "Mass"),
        (3, 53, "制图", "Author"),
        (48, 53, "审核", "Checked"),
        (93, 53, "批准", "Approved"),
        (138, 53, "日期", "Date"),
    ]:
        text(dx, dy, caption)
        text(dx + 14, dy, "-" if key else sheet["size"], key)
    if projection:
        # Truncated cone, small end left. The two circles swap sides.
        mid = ty + 41
        cone, circle = (tx + 151, tx + 171) if projection == "first" else (tx + 163, tx + 154)
        symbol = ET.SubElement(
            root, "g", {"id": projection + "-angle", "fill": "none", "stroke": "black", "stroke-width": "0.5"}
        )
        ET.SubElement(symbol, "path", d=f"M {cone} {mid - 1.75} l 9 -1.75 v 7 l -9 -1.75 Z")
        for r in ("3.5", "1.75"):
            ET.SubElement(symbol, "circle", cx=str(circle), cy=str(mid), r=r)
        ET.SubElement(
            symbol,
            "path",
            {
                "d": f"M {tx + 148} {mid} h 29 M {circle} {mid - 4.5} v 9",
                "stroke-width": "0.18",
                "stroke-dasharray": "3 0.6 0.3 0.6",
            },
        )
    else:
        text(148, 43, "投影")
        text(162, 43, "-", "Projection")
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def main():
    configure_console()
    parser = argparse.ArgumentParser(description="输出 GB/T 14689 基本图幅 JSON，可另建简式 SVG 项目图框")
    parser.add_argument("size", choices=PAPER)
    parser.add_argument("--portrait", action="store_true", help="竖向，默认横向")
    parser.add_argument("--binding", action="store_true", help="左侧装订，默认不装订")
    parser.add_argument("--projection", choices=("first", "third"), help="按明确要求绘制投影符号，默认留栏")
    parser.add_argument("--svg", type=Path, help="新建 FreeCAD TechDraw SVG 模板，不覆盖")
    args = parser.parse_args()
    sheet = sheet_spec(args.size, args.portrait, args.binding)
    if args.projection and not args.svg:
        parser.error("--projection 仅用于 --svg 图框")
    if args.svg:
        if args.svg.suffix.lower() != ".svg":
            parser.error("请指定 .svg 新文件")
        try:
            with args.svg.open("xb") as stream:
                stream.write(template(sheet, args.projection))
        except OSError as exc:
            parser.error(str(exc))
    print(json.dumps(sheet, indent=2))


if __name__ == "__main__":
    main()
