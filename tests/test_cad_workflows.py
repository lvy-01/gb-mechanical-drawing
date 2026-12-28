"""Integration tests against installed CAD engines; missing engines are skipped."""

import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / "skills" / "gb-mechanical-drawing" / "scripts" / "cad"
SVG = "{http://www.w3.org/2000/svg}"


def run_program(command, **kwargs):
    return subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
        **kwargs,
    )


def report_at(path):
    return json.loads((path / "report.json").read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CADAssertions(unittest.TestCase):
    def assert_vector(self, actual, expected, places=4):
        self.assertEqual(len(actual), len(expected))
        for observed, target in zip(actual, expected):
            self.assertAlmostEqual(observed, target, places=places)

    def assert_result(self, process, code=0):
        self.assertEqual(process.returncode, code, process.stdout + "\n" + process.stderr)


class FreeCADWorkflowTest(CADAssertions):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("freecad_inspect", CAD / "freecad_inspect.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            cls.executable = module.find_freecad(os.environ.get("GB_DRAWING_FREECAD"))
        except FileNotFoundError as exc:
            raise unittest.SkipTest(str(exc))
        cls.temp = tempfile.TemporaryDirectory(prefix="gbcad-freecad-test-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        cls.step = cls.base / "带通孔 fixture.step"
        cls.native = cls.base / "Nested model.FCStd"
        cls.surface = cls.base / "Surface.step"
        fixture = f"""
import FreeCAD as A, Part
doc = A.newDocument("GBCadFixture")
container = doc.addObject("App::Part", "Container")
container.Placement.Base = A.Vector(100, 20, 3)
obj = doc.addObject("Part::Feature", "Final")
obj.Shape = Part.makeBox(60, 40, 15).cut(Part.makeCylinder(5, 15, A.Vector(20, 10, 0)))
obj.Shape.exportStep({str(cls.step)!r})
obj.Placement.Base = A.Vector(5, 7, 9)
container.addObject(obj)
doc.recompute()
doc.saveAs({str(cls.native)!r})
Part.makePlane(20, 10).exportStep({str(cls.surface)!r})
A.closeDocument(doc.Name)
"""
        process = cls.console(fixture)
        if process.returncode or not all(path.is_file() for path in (cls.step, cls.native, cls.surface)):
            raise RuntimeError("FreeCAD fixture creation failed: " + process.stdout + process.stderr)

    @classmethod
    def console(cls, script):
        return run_program(
            [
                cls.executable,
                "--console",
                "--safe-mode",
                "--user-cfg",
                str(cls.base / "user.cfg"),
                "--system-cfg",
                str(cls.base / "system.cfg"),
            ],
            input="exec(" + ascii(script) + ")\n",
        )

    def inspect(self, source, output, *options):
        return run_program(
            [
                sys.executable,
                str(CAD / "freecad_inspect.py"),
                str(source),
                "--output-dir",
                str(output),
                "--freecad",
                self.executable,
                *options,
            ]
        )

    def test_editable_techdraw_frame_survives_reopen(self):
        template = self.base / "A4 图框.svg"
        saved = self.base / "定位板.FCStd"
        evidence = self.base / "reopened.json"
        self.assert_result(
            run_program(
                [
                    sys.executable,
                    str(CAD.parent / "frame.py"),
                    "A4",
                    "--binding",
                    "--portrait",
                    "--projection",
                    "first",
                    "--svg",
                    str(template),
                ]
            )
        )
        process = self.console(f"""
import FreeCAD as A, TechDraw, json
from pathlib import Path
doc = A.newDocument("FrameRoundtrip")
page = doc.addObject("TechDraw::DrawPage","Page")
template = doc.addObject("TechDraw::DrawSVGTemplate","Template")
template.Template = {str(template)!r}
page.Template = template
doc.recompute()
fields = dict(template.EditableTexts)
fields["Title"] = "定位板"
template.EditableTexts = fields
doc.recompute()
doc.saveAs({str(saved)!r})
A.closeDocument(doc.Name)
reloaded = A.openDocument({str(saved)!r})
reloaded.recompute()
form = reloaded.Page.Template
result = [form.Width.Value, form.Height.Value, dict(form.EditableTexts)]
Path({str(evidence)!r}).write_text(json.dumps(result),encoding="utf-8")
A.closeDocument(reloaded.Name)
""")
        self.assert_result(process)
        self.assertTrue(evidence.is_file(), process.stdout + process.stderr)
        width, height, fields = json.loads(evidence.read_text(encoding="utf-8"))
        self.assert_vector([width, height], [210, 297])
        self.assertEqual(fields["Title"], "定位板")
        self.assertTrue({"Scale", "Number", "Approved", "Material"} <= fields.keys())

    def test_asymmetric_solid_first_angle_and_dxf(self):
        output = self.base / "step output"
        original_digest = digest(self.step)
        self.assert_result(self.inspect(self.step, output, "--hidden", "--dxf"))
        report = report_at(output)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["units"]["length"], "mm")
        self.assert_vector(report["bbox"]["size"], [60, 40, 15])
        self.assertAlmostEqual(report["objects"][0]["volume_mm3"], 60 * 40 * 15 - math.pi * 25 * 15)
        self.assertEqual(report["objects"][0]["solids"], 1)
        self.assertTrue(report["objects"][0]["valid"])

        views = report["views"]["views"]
        self.assert_vector(views["front"]["size_mm"], [60, 15])
        self.assert_vector(views["top"]["size_mm"], [60, 40])
        self.assert_vector(views["left"]["size_mm"], [40, 15])
        self.assertGreater(views["top"]["position_mm"][1], views["front"]["position_mm"][1])
        self.assertGreater(views["left"]["position_mm"][0], views["front"]["position_mm"][0])
        document = ET.parse(output / "first-angle.svg").getroot()
        top = document.find(f"{SVG}g[@id='top']")
        circle = top.find(".//" + SVG + "circle")
        self.assertIsNotNone(circle)
        self.assert_vector([float(circle.get(key)) for key in ("cx", "cy", "r")], [20, 10, 5])
        self.assertTrue(any(element.get("stroke-width") == "0.25" for element in document.iter()))
        self.assertTrue((output / "first-angle.dxf").is_file())

        # ezdxf is optional for CAD workflows, but when the DXF checker
        # dependency is present verify actual entity geometry and units.
        if importlib.util.find_spec("ezdxf"):
            import ezdxf
            import ezdxf.bbox

            drawing = ezdxf.readfile(output / "first-angle.dxf")
            self.assertEqual(drawing.units, 4)
            self.assertFalse(drawing.audit().errors)
            msp = drawing.modelspace()
            for layer, name in [("FrontView", "front"), ("TopView", "top"), ("LeftView", "left")]:
                entities = [entity for entity in msp if entity.dxf.layer == layer]
                bounds = ezdxf.bbox.extents(entities)
                self.assert_vector(list(bounds.size)[:2], views[name]["size_mm"])
            hole = next(entity for entity in msp.query("CIRCLE") if entity.dxf.layer == "TopView")
            top_x, top_y = views["top"]["position_mm"]
            sheet_h = report["views"]["sheet_size_mm"][1]
            self.assert_vector(list(hole.dxf.center)[:2], [top_x + 20, sheet_h - top_y - 30])
            self.assertAlmostEqual(hole.dxf.radius, 5)

        self.assertEqual(digest(self.step), original_digest)
        original_report = digest(output / "report.json")
        self.assert_result(self.inspect(self.step, output), 2)
        self.assertEqual(digest(output / "report.json"), original_report)

    def test_native_selection_and_parent_placement(self):
        enumerated = self.base / "list"
        self.assert_result(self.inspect(self.native, enumerated, "--list-objects"))
        report = report_at(enumerated)
        self.assertEqual(report["status"], "listed")
        self.assertIn("Final", [item["name"] for item in report["objects"]])
        self.assertIsNone(report["views"])
        output = self.base / "native output"
        before = digest(self.native)
        self.assert_result(self.inspect(self.native, output, "--object", "Final"))
        report = report_at(output)
        self.assert_vector(report["bbox"]["min"], [105, 27, 12])
        self.assert_vector(report["bbox"]["size"], [60, 40, 15])
        self.assertEqual(digest(self.native), before)

    def test_invalid_selection_and_surface(self):
        missing = self.base / "absent"
        self.assert_result(self.inspect(self.native, missing, "--object", "NotAnObject"), 2)
        self.assertFalse(missing.exists())
        output = self.base / "surface output"
        self.assert_result(self.inspect(self.surface, output), 1)
        report = report_at(output)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["objects"][0]["solids"], 0)
        self.assertTrue(report["issues"])


class BlenderWorkflowTest(CADAssertions):
    @classmethod
    def setUpClass(cls):
        cls.bpy_python = os.environ.get("GB_DRAWING_BPY_PYTHON")
        cls.blender = (
            os.environ.get("GB_DRAWING_BLENDER")
            or shutil.which("blender")
            or (
                "/Applications/Blender.app/Contents/MacOS/Blender"
                if Path("/Applications/Blender.app/Contents/MacOS/Blender").is_file()
                else None
            )
        )
        if not cls.blender and not cls.bpy_python:
            if importlib.util.find_spec("bpy"):
                cls.bpy_python = sys.executable
            else:
                raise unittest.SkipTest("Blender executable or compatible bpy Python not available")
        cls.temp = tempfile.TemporaryDirectory(prefix="gbcad-blender-test-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        cls.native = cls.base / "Metric object.blend"
        cls.stl = cls.base / "Unitless mesh.stl"
        cls.obj = cls.base / "Axis check.obj"
        fixture = f"""
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.system = "METRIC"
bpy.context.scene.unit_settings.scale_length = 0.001
bpy.ops.mesh.primitive_cube_add(size=1)
obj = bpy.context.object
obj.scale = (60, 40, 15)
obj.location = (5, 7, 9)
bpy.ops.wm.stl_export(filepath={str(cls.stl)!r})
bpy.ops.wm.obj_export(filepath={str(cls.obj)!r})
modifier = obj.modifiers.new("Repeat", "ARRAY")
modifier.count = 2
modifier.relative_offset_displace = (1.25, 0, 0)
bpy.ops.wm.save_as_mainfile(filepath={str(cls.native)!r})
"""
        if cls.blender:
            command = [
                cls.blender,
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "2",
                "--python-expr",
                fixture,
            ]
        else:
            command = [cls.bpy_python, "-c", fixture]
        process = run_program(command)
        if process.returncode or not all(path.is_file() for path in (cls.native, cls.stl, cls.obj)):
            raise RuntimeError("Blender fixture creation failed: " + process.stdout + process.stderr)

    def inspect(self, source, output, *options):
        if self.blender:
            command = [
                self.blender,
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "2",
                "--python",
                str(CAD / "blender_inspect.py"),
                "--",
            ]
        else:
            command = [self.bpy_python, str(CAD / "blender_inspect.py")]
        return run_program([*command, str(source), "--output-dir", str(output), *options])

    def test_evaluated_geometry_and_unit_scale(self):
        output = self.base / "native output"
        original = digest(self.native)
        self.assert_result(self.inspect(self.native, output))
        report = report_at(output)
        self.assertEqual(report["status"], "ok")
        self.assert_vector(report["bbox_mm"]["size"], [135, 40, 15])
        self.assertEqual(report["objects"][0]["faces"], 12)
        self.assertEqual(report["objects"][0]["boundary_edges"], 0)
        self.assertEqual(report["views"]["scale"], "screen-fit")
        document = ET.parse(output / "mesh-preview.svg").getroot()
        for name in ("front", "top", "left"):
            self.assertIsNotNone(document.find(f"{SVG}g[@id='{name}']/{SVG}path"))
        self.assertEqual(digest(self.native), original)

        old_report = digest(output / "report.json")
        self.assert_result(self.inspect(self.native, output), 2)
        self.assertEqual(digest(output / "report.json"), old_report)

    def test_unitless_and_axis_conversion(self):
        unknown = self.base / "unknown scale"
        self.assert_result(self.inspect(self.stl, unknown), 1)
        report = report_at(unknown)
        self.assertIsNone(report["bbox_mm"])
        self.assertIsNone(report["units"]["mm_per_unit"])
        self.assertEqual(report["status"], "review")

        output = self.base / "STL known"
        self.assert_result(self.inspect(self.stl, output, "--mm-per-unit", "1", "--max-edges", "20"))
        self.assert_vector(report_at(output)["bbox_mm"]["size"], [60, 40, 15])

        obj_output = self.base / "OBJ known"
        self.assert_result(self.inspect(self.obj, obj_output, "--mm-per-unit", "1"))
        self.assert_vector(report_at(obj_output)["bbox_mm"]["size"], [60, 40, 15])

    def test_open_surface_and_preview_limit(self):
        triangle = self.base / "open.obj"
        triangle.write_text("v 0 0 0\nv 2 0 0\nv 0 3 0\nf 1 2 3\n", encoding="utf-8")
        output = self.base / "open"
        self.assert_result(
            self.inspect(
                triangle,
                output,
                "--mm-per-unit",
                "1",
                "--forward-axis",
                "Y",
                "--up-axis",
                "Z",
                "--max-edges",
                "2",
            ),
            1,
        )
        report = report_at(output)
        self.assertEqual(report["objects"][0]["boundary_edges"], 3)
        self.assertIsNone(report["views"])
        self.assertFalse((output / "mesh-preview.svg").exists())


if __name__ == "__main__":
    unittest.main()
