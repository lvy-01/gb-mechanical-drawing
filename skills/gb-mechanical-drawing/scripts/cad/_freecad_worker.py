"""Internal worker for freecad_inspect.py. Requires FreeCAD console Python."""

import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

import FreeCAD as App
import Part
import TechDraw

LIMITATIONS = [
    "B-rep geometry and stored FCStd shape inspection only; no document recompute.",
    "STEP/FCStd geometry cannot establish thread intent, material, tolerances or design approval.",
    "SVG is a 1:1 geometry preview, not a standard sheet or an editable dimension drawing.",
    "Assembly interference, face intersections and full manufacturing check require separate review.",
]


def bbox(shape):
    box = shape.BoundBox
    low = [float(box.XMin), float(box.YMin), float(box.ZMin)]
    high = [float(box.XMax), float(box.YMax), float(box.ZMax)]
    if not all(math.isfinite(v) for v in low + high) or any(a > b for a, b in zip(low, high)):
        raise ValueError("Shape has invalid bounding box")
    return {"min": low, "max": high, "size": [b - a for a, b in zip(low, high)]}


def describe_shape(name, label, type_id, shape):
    result = {
        "name": name,
        "label": label,
        "type": type_id,
        "shape_type": shape.ShapeType,
        "valid": bool(shape.isValid()),
        "solids": len(shape.Solids),
        "shells": len(shape.Shells),
        "faces": len(shape.Faces),
        "edges": len(shape.Edges),
        "vertices": len(shape.Vertexes),
        "bbox": bbox(shape),
        "volume_mm3": sum(float(solid.Volume) for solid in shape.Solids),
    }
    return result


def global_shape(obj):
    # The Shape already carries its own placement. Apply only the containing
    # coordinate system transform for nested App::Part/Body objects.
    shape = obj.Shape.copy()
    if hasattr(obj, "getGlobalPlacement") and "Placement" in obj.PropertiesList:
        parent_placement = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
        shape.Placement = parent_placement.multiply(shape.Placement)
    return shape


def first_angle_shapes(shape):
    origin = App.Vector(0, 0, 0)
    axis_x = App.Vector(1, 0, 0)
    axis_z = App.Vector(0, 0, 1)
    # Source convention: front eye -Y, top eye +Z, left eye -X.
    # Transform camera-right, camera-up, eye-direction to +X,+Y,+Z.
    front = shape.copy()
    front.rotate(origin, axis_x, -90)
    top = shape.copy()
    left = shape.copy()
    left.rotate(origin, axis_z, 90)
    left.rotate(origin, axis_x, -90)
    return {"front": front, "top": top, "left": left}


def first_angle_svg(shape, projected, output, include_hidden):
    axis_z = App.Vector(0, 0, 1)
    width, depth, height = bbox(shape)["size"]
    margin = 12
    gap = 22
    paper_w = max(110, 2 * margin + width + gap + depth)
    paper_h = 2 * margin + height + gap + depth + 8
    directions = [
        ("front", projected["front"], margin, margin + 8, ["+X", "+Z", "-Y"]),
        ("top", projected["top"], margin, margin + 8 + height + gap, ["+X", "+Y", "+Z"]),
        ("left", projected["left"], margin + width + gap, margin + 8, ["-Y", "+Z", "-X"]),
    ]
    svg = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "width": f"{paper_w:.9g}mm",
            "height": f"{paper_h:.9g}mm",
            "viewBox": f"0 0 {paper_w:.9g} {paper_h:.9g}",
        },
    )
    ET.SubElement(svg, "rect", {"width": "100%", "height": "100%", "fill": "white"})
    visible = {"stroke-width": "0.5"}
    hidden = {"stroke-width": "0.25", "stroke-dasharray": "3,1.5"}
    line_mode = "ShowHiddenLines" if include_hidden else "Plain"
    views = {}
    for name, rotated, x, y, axes in directions:
        box = bbox(rotated)
        view_w, view_h = box["size"][:2]
        fragment = TechDraw.projectToSVG(
            rotated,
            axis_z,
            line_mode,
            0.01,
            visible,
            visible,
            visible,
            hidden,
            hidden,
            hidden,
        )
        wrapper = ET.fromstring("<wrapper>" + fragment + "</wrapper>")
        if not list(wrapper):
            raise ValueError(f"Projection {name} returned no geometry")
        # TechDraw's fragment already flips vertical SVG coordinates. Translate
        # projected min-X and max-Y onto the assigned sheet origin.
        group = ET.SubElement(
            svg,
            "g",
            {
                "id": name,
                "transform": f"translate({x - box['min'][0]:.12g} {y + box['max'][1]:.12g})",
            },
        )
        for index, element in enumerate(wrapper.iter()):
            if "id" in element.attrib:
                element.attrib["id"] = f"{name}-{index}"
        group.extend(list(wrapper))
        label = ET.SubElement(
            svg,
            "text",
            {
                "x": f"{x:.9g}",
                "y": f"{y + view_h + 5:.9g}",
                "font-size": "3.5",
                "fill": "#444",
                "font-family": "sans-serif",
            },
        )
        label.text = name.capitalize()
        views[name] = {
            "position_mm": [x, y],
            "size_mm": [view_w, view_h],
            "paper_right_up_eye_axes": axes,
        }
    title = ET.SubElement(
        svg,
        "text",
        {
            "x": str(margin),
            "y": str(margin),
            "font-size": "3.5",
            "font-family": "sans-serif",
            "fill": "#444",
        },
    )
    title.text = "First-angle geometry preview | 1:1 | mm"
    ET.ElementTree(svg).write(output, encoding="utf-8", xml_declaration=True)
    return {
        "file": output.name,
        "projection": "first-angle",
        "scale": 1.0,
        "hidden_lines": include_hidden,
        "sheet_size_mm": [paper_w, paper_h],
        "views": views,
    }


def first_angle_dxf(projected, layout, output, include_hidden):
    """Use TechDraw's native DXF exporter with a temporary blank page."""
    page_w, page_h = layout["sheet_size_mm"]
    template_path = output.with_name("temporary-template.svg")
    template_path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{page_w}mm" height="{page_h}mm" '
        f'viewBox="0 0 {page_w} {page_h}"></svg>',
        encoding="utf-8",
    )
    # FreeCAD 1.0 can return from recompute() with its projections still
    # queued. In a headless console there may be no Qt event dispatcher yet.
    try:
        from PySide import QtCore
    except ImportError:
        QtCore = None
    app = None
    if QtCore is not None:
        app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication(["gb-drawing"])
    doc = App.newDocument("GBCadProjection")
    try:
        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = str(template_path)
        page.Template = template
        views = []
        for name, shape in projected.items():
            item = layout["views"][name]
            x, y = item["position_mm"]
            w, h = item["size_mm"]
            feature = doc.addObject("Part::Feature", name.capitalize() + "Model")
            feature.Shape = shape
            view = doc.addObject("TechDraw::DrawViewPart", name.capitalize() + "View")
            view.Source = [feature]
            view.Direction = App.Vector(0, 0, 1)
            view.XDirection = App.Vector(1, 0, 0)
            view.HardHidden = include_hidden
            view.SmoothHidden = include_hidden
            view.ScaleType = "Custom"
            view.Scale = 1.0
            page.addView(view)
            # TechDraw uses view centers measured from the lower-left.
            view.X = x + w / 2
            view.Y = page_h - y - h / 2
            views.append(view)
        doc.recompute()
        if app is not None:
            pool = QtCore.QThreadPool.globalInstance()
            idle = 0
            # Completing one hidden-line pass can enqueue a second operation.
            # Pump queued completions as well as waiting for worker threads.
            # The calling process bounds the whole job with --timeout.
            while idle < 3:
                done = pool.waitForDone(50)
                app.processEvents()
                idle = idle + 1 if done and pool.activeThreadCount() == 0 else 0
        if any(not view.getVisibleEdges() for view in views):
            raise RuntimeError("TechDraw page contains an empty view")
        TechDraw.writeDXFPage(page, str(output))
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("TechDraw did not write a DXF file")
        return output.name
    finally:
        App.closeDocument(doc.Name)


def run(job):
    source = Path(job["source"])
    output = Path(job["output"])
    report = {
        "schema_version": 1,
        "engine": {"name": "FreeCAD", "version": App.Version()},
        "source": str(source),
        "units": {"length": "mm", "provenance": "FreeCAD internal units"},
        "status": "ok",
        "bbox": None,
        "objects": [],
        "views": None,
        "issues": [],
        "limitations": LIMITATIONS,
    }
    doc = None
    try:
        if source.suffix.lower() == ".fcstd":
            doc = App.openDocument(str(source))
            if job["list_objects"]:
                report["status"] = "listed"
                for obj in doc.Objects:
                    stored = getattr(obj, "Shape", None)
                    if stored is not None and not stored.isNull():
                        report["objects"].append(
                            {
                                "name": obj.Name,
                                "label": obj.Label,
                                "type": obj.TypeId,
                                "solid_count": len(stored.Solids),
                            }
                        )
                report["limitations"] = LIMITATIONS + [
                    "Choose only final physical objects by internal name, not every history feature."
                ]
                return report
            selected = []
            for name in job["objects"]:
                obj = doc.getObject(name)
                if obj is None or not hasattr(obj, "Shape") or obj.Shape.isNull():
                    raise ValueError(f"No stored B-rep shape for FCStd object: {name}")
                if obj.TypeId == "App::Link":
                    raise ValueError(
                        f"App::Link transform is ambiguous for {name}; export selected assembly to STEP"
                    )
                selected.append((obj.Name, obj.Label, obj.TypeId, global_shape(obj)))
        else:
            shape = Part.read(str(source))
            if shape.isNull():
                raise ValueError("STEP contained no B-rep shape")
            selected = [(source.stem, source.stem, "STEP", shape)]

        shapes = []
        for name, label, type_id, shape in selected:
            item = describe_shape(name, label, type_id, shape)
            report["objects"].append(item)
            shapes.append(shape)
            if not item["valid"]:
                report["issues"].append(f"{name}: OCC shape validity check failed")
            if item["solids"] == 0:
                report["issues"].append(f"{name}: no closed solid found")
        combined = shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)
        report["bbox"] = bbox(combined)
        if all(item["valid"] for item in report["objects"]):
            try:
                projected = first_angle_shapes(combined)
                report["views"] = first_angle_svg(
                    combined,
                    projected,
                    output / "first-angle.svg",
                    job["hidden"],
                )
            except (RuntimeError, AttributeError, OSError, ValueError, ET.ParseError) as exc:
                report["issues"].append(f"TechDraw projection failed: {exc}")
            if report["views"] is not None and job["dxf"]:
                try:
                    report["views"]["dxf_file"] = first_angle_dxf(
                        projected,
                        report["views"],
                        output / "first-angle.dxf",
                        job["hidden"],
                    )
                    report["limitations"] = LIMITATIONS + [
                        "DXF contains TechDraw geometric entities only; reopen to verify geometry, layers and units before adding dimensions."
                    ]
                except (RuntimeError, AttributeError, OSError, ValueError, ET.ParseError) as exc:
                    report["issues"].append(f"TechDraw DXF export failed: {exc}")
        if report["issues"]:
            report["status"] = "review"
        return report
    finally:
        if doc is not None:
            App.closeDocument(doc.Name)


if "JOB" in globals():
    job = globals()["JOB"]
    report = run(job)
    # report is written last; the outer process checks its presence, since the
    # interactive console can print an exception while returning exit code 0.
    (Path(job["output"]) / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
