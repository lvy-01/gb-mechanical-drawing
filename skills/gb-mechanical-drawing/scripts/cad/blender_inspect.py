#!/usr/bin/env python3
"""Inspect evaluated Blender mesh geometry and export a wireframe SVG preview."""

import argparse
import io
import json
import math
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import bmesh
import bpy

LIMITATIONS = [
    "Only evaluated mesh instances in the current scene/dependency graph are included.",
    "The wireframe shows all edges, including occluded edges; no hidden-line removal.",
    "No B-rep surfaces, precise arc/thread semantics, tolerance or manufacturing compliance checks.",
    "Topology counts are local to each mesh; inter-object intersections and self-intersections are unchecked.",
    "SVG is normalized for screen viewing, with no physical print scale.",
    "Importers may weld or reinterpret mesh data. Audit is of the imported/evaluated mesh, not raw file topology.",
]


def bounding_box(points):
    if not points:
        return None
    if any(not math.isfinite(value) for point in points for value in point):
        raise ValueError("A mesh contains non-finite world coordinates")
    low = [min(point[i] for point in points) for i in range(3)]
    high = [max(point[i] for point in points) for i in range(3)]
    return {"min": low, "max": high, "size": [hi - lo for lo, hi in zip(low, high)]}


def combine_bounds(boxes):
    return bounding_box([point for box in boxes if box is not None for point in (box["min"], box["max"])])


def in_mm(box, factor):
    if box is None or factor is None:
        return None
    result = {key: [value * factor for value in values] for key, values in box.items()}
    if any(not math.isfinite(value) for values in result.values() for value in values):
        raise ValueError("Physical dimensions overflow the supported numeric range")
    return result


def load_model(source, forward_axis, up_axis):
    if source.suffix.lower() == ".blend":
        if forward_axis or up_axis:
            raise ValueError("Axis conversion switches apply only to STL and OBJ")
        # Disallow Python auto-execution in the source .blend, even when
        # invoking this script through the bpy Python module.
        result = bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
        import_axes = None
    else:
        if bool(forward_axis) != bool(up_axis):
            raise ValueError("--forward-axis and --up-axis must be supplied together")
        if forward_axis is None:
            forward_axis, up_axis = ("Y", "Z") if source.suffix.lower() == ".stl" else ("NEGATIVE_Z", "Y")
        if forward_axis[-1] == up_axis[-1]:
            raise ValueError("Forward and up axes must be perpendicular")
        import_axes = {"forward_axis": forward_axis, "up_axis": up_axis}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if source.suffix.lower() == ".stl":
            result = bpy.ops.wm.stl_import(
                filepath=str(source),
                global_scale=1.0,
                use_scene_unit=False,
                use_mesh_validate=False,
                **import_axes,
            )
        elif source.suffix.lower() == ".obj":
            result = bpy.ops.wm.obj_import(
                filepath=str(source),
                global_scale=1.0,
                validate_meshes=False,
                **import_axes,
            )
    if "FINISHED" not in result:
        raise RuntimeError(f"Blender did not finish loading the model: {result}")
    bpy.context.view_layer.update()
    return import_axes


def unit_evidence(source, override):
    settings = bpy.context.scene.unit_settings
    declared = (
        1000.0 * settings.scale_length
        if (source.suffix.lower() == ".blend" and settings.system in {"METRIC", "IMPERIAL"})
        else None
    )
    if declared is not None and (not math.isfinite(declared) or declared <= 0):
        raise ValueError("Scene has invalid length conversion")
    if override is not None:
        factor = override
        provenance = "explicit --mm-per-unit"
    else:
        factor = declared
        provenance = "scene.unit_settings.scale_length" if declared is not None else "unknown"
    return {
        "length": "mm" if factor is not None else "Blender units",
        "mm_per_unit": factor,
        "provenance": provenance,
        "scene_system": settings.system,
        "scene_scale_length": settings.scale_length,
        "scene_declared_mm_per_unit": declared,
    }


def topology(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return {
            "vertices": len(bm.verts),
            "edges": len(bm.edges),
            "faces": len(bm.faces),
            "boundary_edges": sum(edge.is_boundary for edge in bm.edges),
            "wire_edges": sum(edge.is_wire for edge in bm.edges),
            "edges_with_more_than_two_faces": sum(len(edge.link_faces) > 2 for edge in bm.edges),
            "non_manifold_vertices": sum(not vertex.is_manifold for vertex in bm.verts),
            "loose_vertices": sum(not vertex.link_edges for vertex in bm.verts),
            "inconsistent_winding_edges": sum(
                edge.is_manifold and not edge.is_contiguous for edge in bm.edges
            ),
            "zero_area_faces": sum(face.calc_area() <= 0 for face in bm.faces),
        }
    finally:
        bm.free()


def collect_meshes(factor, max_edges):
    graph = bpy.context.evaluated_depsgraph_get()
    objects = []
    issues = []
    preview = []
    omitted = []
    total_edges = 0
    for instance in graph.object_instances:
        obj = instance.object
        # Instancers can have display geometry disabled while their generated
        # instances remain part of the evaluated scene.
        if not instance.show_self:
            continue
        if obj.type != "MESH":
            if obj.type not in {"EMPTY", "CAMERA", "LIGHT"}:
                omitted.append({"name": obj.name, "type": obj.type})
            continue
        matrix = instance.matrix_world.copy()
        mesh = obj.to_mesh()
        if mesh is None:
            issues.append(f"{obj.name}: evaluated mesh unavailable")
            continue
        try:
            points = [tuple(matrix @ vertex.co) for vertex in mesh.vertices]
            box = bounding_box(points)
            counts = topology(mesh)
            determinant = float(matrix.to_3x3().determinant())
            if not math.isfinite(determinant):
                raise ValueError(f"{obj.name}: non-finite transform determinant")
            item = {
                "name": obj.name,
                "is_instance": bool(instance.is_instance),
                "matrix_world": [list(row) for row in matrix],
                "bbox": box,
                "bbox_mm": in_mm(box, factor),
                "transform_determinant": determinant,
                **counts,
            }
            objects.append(item)
            if not points or counts["faces"] == 0:
                issues.append(f"{obj.name}: empty geometry or no mesh faces")
            for key in (
                "boundary_edges",
                "wire_edges",
                "edges_with_more_than_two_faces",
                "non_manifold_vertices",
                "loose_vertices",
                "inconsistent_winding_edges",
                "zero_area_faces",
            ):
                if counts[key]:
                    issues.append(f"{obj.name}: {key}={counts[key]}")
            if determinant <= 0:
                issues.append(f"{obj.name}: mirrored or singular world transform; check orientation")
            total_edges += counts["edges"]
            if total_edges <= max_edges:
                preview.append((points, [tuple(edge.vertices) for edge in mesh.edges]))
            else:
                # Continue all geometry and topology checks without crowding
                # the preview or retaining an unbounded edge buffer.
                preview.clear()
        finally:
            obj.to_mesh_clear()
    return objects, issues, preview, omitted, total_edges


def wireframe_svg(box, geometry, output):
    page_w, page_h = 1100, 820
    margin, gap, title_space = 35, 55, 30
    width, depth, height = box["size"]
    min_x = box["min"][0]
    max_y, max_z = box["max"][1:]
    if width == depth == height == 0:
        raise ValueError("Mesh bounds collapse to one point")
    scale = min(
        (page_w - 2 * margin - gap) / max(width + depth, 1e-9),
        (page_h - 2 * margin - gap - title_space) / max(height + depth, 1e-9),
    )

    svg = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "width": str(page_w),
            "height": str(page_h),
            "viewBox": f"0 0 {page_w} {page_h}",
        },
    )
    ET.SubElement(svg, "rect", {"width": "100%", "height": "100%", "fill": "#ffffff"})

    def label(x, y, text, size):
        loc = ET.SubElement(
            svg,
            "text",
            {
                "x": str(x),
                "y": str(y),
                "font-size": str(size),
                "font-family": "sans-serif",
                "fill": "#333333",
            },
        )
        loc.text = text

    label(margin, margin - 5, "Evaluated mesh wireframe | first-angle layout | NOT TO SCALE", 16)
    y0 = margin + title_space
    panels = [
        ("front", margin, y0, height, lambda v: (v[0] - min_x, max_z - v[2])),
        ("top", margin, y0 + height * scale + gap, depth, lambda v: (v[0] - min_x, max_y - v[1])),
        ("left", margin + width * scale + gap, y0, height, lambda v: (max_y - v[1], max_z - v[2])),
    ]
    for name, x0, y0, panel_height, project in panels:
        group = ET.SubElement(
            svg,
            "g",
            {
                "id": name,
                "fill": "none",
                "stroke": "#202020",
                "stroke-width": "0.65",
                "stroke-opacity": "0.65",
            },
        )
        for points, edges in geometry:
            projected = [project(point) for point in points]
            commands = []
            for start, end in edges:
                x1, y1 = projected[start]
                x2, y2 = projected[end]
                commands.append(
                    f"M{x0 + scale * x1:.4f},{y0 + scale * y1:.4f}"
                    f"L{x0 + scale * x2:.4f},{y0 + scale * y2:.4f}"
                )
            if commands:
                ET.SubElement(group, "path", {"d": " ".join(commands)})
        label(x0, y0 + panel_height * scale + 20, name.capitalize(), 15)
    ET.ElementTree(svg).write(output, encoding="utf-8", xml_declaration=True)


def run(args):
    source = Path(args.source).expanduser().resolve(strict=True)
    if not source.is_file() or source.suffix.lower() not in (".blend", ".stl", ".obj"):
        raise ValueError("Source must be a .blend, .stl or .obj file")
    output = Path(args.output_dir).expanduser()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output directory already exists: {output}")
    if not output.parent.is_dir():
        raise FileNotFoundError(f"Output parent directory does not exist: {output.parent}")
    if args.mm_per_unit is not None and (not math.isfinite(args.mm_per_unit) or args.mm_per_unit <= 0):
        raise ValueError("--mm-per-unit must be finite and positive")
    if args.max_edges < 1:
        raise ValueError("--max-edges must be positive")

    import_axes = load_model(source, args.forward_axis, args.up_axis)
    units = unit_evidence(source, args.mm_per_unit)
    factor = units["mm_per_unit"]
    objects, issues, geometry, omitted, total_edges = collect_meshes(factor, args.max_edges)
    bounds = combine_bounds([item["bbox"] for item in objects])
    if factor is None:
        issues.append("Physical scale unknown; supply --mm-per-unit from source dimensions")
    if omitted:
        issues.append("Unsupported non-mesh scene geometry omitted; convert or examine separately")
    if bounds is None or not objects:
        issues.append("No evaluated mesh geometry found")
    if total_edges > args.max_edges:
        issues.append(f"Preview skipped: {total_edges} edges exceeds limit {args.max_edges}")
    if total_edges == 0:
        issues.append("No mesh edges for wireframe preview")
    if bounds is not None and not any(bounds["size"]):
        issues.append("All evaluated mesh geometry collapsed to one point")

    preview_name = None
    preview_data = None
    if bounds is not None and any(bounds["size"]) and total_edges and total_edges <= args.max_edges:
        try:
            target = io.BytesIO()
            wireframe_svg(bounds, geometry, target)
            preview_data = target.getvalue()
            preview_name = "mesh-preview.svg"
        except (OSError, ValueError) as exc:
            issues.append(f"SVG creation failed: {exc}")

    report = {
        "schema_version": 1,
        "engine": {"name": "Blender", "version": bpy.app.version_string},
        "source": str(source),
        "status": "review" if issues else "ok",
        "units": units,
        "import_axes": import_axes,
        "bbox": bounds,
        "bbox_mm": in_mm(bounds, factor),
        "objects": objects,
        "omitted_geometry": omitted,
        "views": {
            "file": preview_name,
            "projection": "first-angle",
            "hidden_lines": "all edges; no visibility test",
            "scale": "screen-fit",
        }
        if preview_name
        else None,
        "total_edges": total_edges,
        "issues": issues,
        "limitations": LIMITATIONS,
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    # Reserve the destination only after inspection and output generation.
    output.mkdir()
    if preview_data is not None:
        with (output / preview_name).open("xb") as handle:
            handle.write(preview_data)
    with (output / "report.json").open("x", encoding="utf-8") as handle:
        handle.write(serialized)
    print(f"Blender report: {output / 'report.json'} ({report['status']})")
    return 1 if issues else 0


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(
                encoding=stream.encoding if stream.isatty() else "utf-8", errors="backslashreplace"
            )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help=".blend/.stl/.obj file")
    parser.add_argument("--output-dir", required=True, help="New output directory (must not exist)")
    parser.add_argument("--mm-per-unit", type=float, help="Physical mm represented by one Blender unit")
    axes = ("X", "Y", "Z", "NEGATIVE_X", "NEGATIVE_Y", "NEGATIVE_Z")
    parser.add_argument("--forward-axis", choices=axes, help="Source forward axis for STL/OBJ")
    parser.add_argument("--up-axis", choices=axes, help="Source up axis for STL/OBJ")
    parser.add_argument(
        "--max-edges", default=100000, type=int, help="Skip preview above this mesh edge count"
    )
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Blender inspection failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    # Blender passes script arguments after a literal '--'. The same code
    # also works with a compatible standalone bpy Python module.
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(argv))
