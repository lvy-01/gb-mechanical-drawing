"""End-to-end drawing checks, using paper/feature values with known failure modes."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

SKILL = Path(__file__).resolve().parents[1] / "skills/gb-mechanical-drawing"
EXAMPLES = SKILL / "examples"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
from frame import FREECAD_NS, template
from gbcheck import check, explain
from gbdraw.cn_gb.rules import sheet_spec, tolerance


class StandardsTests(unittest.TestCase):
    def test_linear_thresholds(self):
        for x, deviation in [
            (0.5, 0.1),
            (3, 0.1),
            (6, 0.1),
            (6.01, 0.2),
            (30, 0.2),
            (30.001, 0.3),
            (120, 0.3),
            (120.01, 0.5),
            (400, 0.5),
            (1000, 0.8),
            (2000, 1.2),
            (4000, 2),
        ]:
            with self.subTest(x=x):
                self.assertEqual(tolerance("linear", "m", x)["plus_minus_mm"], deviation)

    def test_unsupported_cells_and_numbers(self):
        for params in [
            ("linear", "m", 0.49),
            ("linear", "f", 2001),
            ("linear", "v", 3),
            ("linear", "m", 4001),
            ("linear", "K", 5),
            ("edge", "m", 0.01),
            ("straightness", "K", 3001),
            ("angle", "f", 0),
            ("edge", "f", float("nan")),
            ("angle", "m", float("inf")),
        ]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                tolerance(*params)

    def test_edges_angles_and_zone_widths(self):
        for kind, grade, length, key, limit in [
            ("edge", "f", 3, "plus_minus_mm", 0.2),
            ("edge", "m", 3.01, "plus_minus_mm", 0.5),
            ("edge", "v", 31, "plus_minus_mm", 4),
            ("angle", "m", 35, "plus_minus_arcmin", 30),
            ("angle", "c", 401, "plus_minus_arcmin", 10),
            ("flatness", "K", 120, "zone_mm", 0.4),
            ("straightness", "H", 30, "zone_mm", 0.05),
            ("perpendicularity", "L", 1001, "zone_mm", 2),
            ("symmetry", "K", 300, "zone_mm", 0.6),
        ]:
            with self.subTest(kind=kind, grade=grade):
                self.assertEqual(tolerance(kind, grade, length)[key], limit)

    def test_all_basic_frames_and_centre_marks(self):
        for size, width, height, c, e in [
            ("A4", 297, 210, 5, 10),
            ("A3", 420, 297, 5, 10),
            ("A2", 594, 420, 10, 10),
            ("A1", 841, 594, 10, 20),
            ("A0", 1189, 841, 10, 20),
        ]:
            for portrait in (False, True):
                for binding in (False, True):
                    with self.subTest(size=size, portrait=portrait, binding=binding):
                        sheet = sheet_spec(size, portrait, binding)
                        w, h = (height, width) if portrait else (width, height)
                        m, left = (c, 25) if binding else (e, e)
                        doc = ET.fromstring(template(sheet, "first"))
                        self.assertEqual(doc.get("viewBox"), f"0 0 {w} {h}")
                        self.assertEqual(doc.get("width"), f"{w}mm")
                        rect = doc.find(".//{*}rect")
                        self.assertEqual(
                            tuple(int(rect.get(k)) for k in ("x", "y", "width", "height")),
                            (left, m, w - left - m, h - 2 * m),
                        )
                        # The lower mark must end at the border if it would cross a title cell.
                        end = h - m if w / 2 >= w - m - 180 else h - m - 5
                        self.assertIn(f"M {w / 2} {h} V {end} ", doc.find(".//{*}path").get("d"))
                        fields = {e.get(f"{{{FREECAD_NS}}}editable") for e in doc.findall(".//{*}text")}
                        self.assertTrue(
                            {"Title", "Number", "Revision", "Scale", "Approved", "Material"} <= fields
                        )

    def test_projection_symbol_sides(self):
        first, third = [ET.fromstring(template(sheet_spec("A3"), method)) for method in ("first", "third")]
        self.assertGreater(
            float(first.find(".//{*}circle").get("cx")), float(third.find(".//{*}circle").get("cx"))
        )
        self.assertIsNone(ET.fromstring(template(sheet_spec("A3"))).find(".//{*}circle"))


class ManifestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "校审 临时.json"
        self.mechanical = json.loads((EXAMPLES / "mechanical.json").read_text(encoding="utf-8"))
        self.electrical = json.loads((EXAMPLES / "electrical.json").read_text(encoding="utf-8"))

    def inspect(self, data, **options):
        self.path.write_text(json.dumps(data), encoding="utf-8")
        return check(self.path, **options)

    def codes(self, data, **options):
        return {f["code"] for f in self.inspect(data, **options)["findings"]}

    def test_examples_strict_and_manual_scope(self):
        for data, options in [
            (self.mechanical, {"personal": True}),
            (self.electrical, {"netlist": EXAMPLES / "netlist.xml"}),
        ]:
            result = self.inspect(data, strict=True, **options)
            self.assertEqual(result["exit_code"], 0)
            self.assertGreater(result["counts"]["manual"], 0)
            self.assertEqual(result["facts"]["system"], "CN/GB")

    def test_different_national_system_not_checked(self):
        for system in ["DE/DIN", "JP/JIS", "INT/ISO", "INT/IEC", "US/ASME", "../GB"]:
            with self.subTest(system=system), self.assertRaises(ValueError):
                self.inspect({**self.mechanical, "system": system})
            with self.assertRaises(ValueError):
                check(EXAMPLES / "netlist.xml", system=system)

    def test_explanations_are_scoped_to_the_reported_edition(self):
        self.mechanical["sheet"]["margins_mm"].update(left=8, top=8)
        self.mechanical["dimensions"][0]["general"]["plus_minus_mm"] = 0.3
        self.mechanical["font"] = "Alternate"
        report = self.inspect(self.mechanical, personal=True)
        explain(report)
        self.assertEqual(
            {item["standard"] for item in report["guidance"]}, {"GB/T 14689-2008", "GB/T 1804-2000"}
        )
        self.assertEqual(len(report["guidance"]), 2)
        self.assertTrue(all(group["sections"] for group in report["guidance"]))

    def test_malformed_does_not_default_to_pass(self):
        for data in (
            None,
            [],
            {},
            {**self.mechanical, "version": True},
            {**self.mechanical, "han_height_mm": True},
            {**self.electrical, "wires": []},
            {**self.mechanical, "unknown": "field"},
            {**self.mechanical, "dimensions": [{"id": "A", "value_mm": float("inf")}]},
            {**self.electrical, "devices": [{}]},
        ):
            with self.subTest(kind=type(data)), self.assertRaises(ValueError):
                self.inspect(data)
        self.path.write_text('{"kind": "mechanical","kind":"electrical"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "重复键"):
            check(self.path)

    def test_sheet_projection_and_controlled_dimensions(self):
        data = self.mechanical
        data["sheet"]["width_mm"] = 421
        data["sheet"]["margins_mm"]["left"] = 5
        data["han_height_mm"] = 2.5
        data["line_widths_mm"]["thick"] = 0.7
        data["views"][1]["y_mm"] = 310
        first = data["dimensions"][0]
        first["general"]["plus_minus_mm"] = 0.3
        first.update(measured_mm=30.4, shown="31.0")
        result = self.inspect(data)
        self.assertEqual(result["exit_code"], 1)
        errors = {f["code"] for f in result["findings"] if f["level"] == "error"}
        self.assertTrue(
            {
                "SHEET.SIZE",
                "SHEET.MARGIN",
                "FONT.HAN_HEIGHT",
                "LINE.RATIO",
                "VIEW.POSITION",
                "VIEW.BOUNDS",
                "DIM.MEASURE",
                "DIM.DISPLAY",
                "DIM.TOLERANCE",
            }
            <= errors
        )

    def test_profile_does_not_override_alternate_valid_design(self):
        data = self.mechanical
        data.update(
            font="Other", scale="1:2.5", projection="third", line_widths_mm={"thin": 0.13, "thick": 0.25}
        )
        data["views"][1]["y_mm"] = 250
        data["views"][2]["x_mm"] = 60
        data["dimensions"][0]["shown"] = "30"
        generic = self.inspect(data, strict=True)
        self.assertEqual(generic["exit_code"], 0)
        personal = self.inspect(data, personal=True)
        self.assertEqual(personal["exit_code"], 0)
        self.assertGreaterEqual(personal["counts"]["warning"], 5)
        self.assertEqual(self.inspect(data, personal=True, strict=True)["exit_code"], 1)
        data["scale"] = "1:0.5"
        self.assertIn("MECH.SCALE", self.codes(data))

    def test_blind_hole_depth_and_unspecified_cells(self):
        data = self.mechanical
        hole = data["holes"][0]
        hole["thread_depth_mm"] = hole["depth_mm"] + 1
        self.assertIn("HOLE.ALLOWANCE", self.codes(data))
        del hole["thread_depth_mm"], hole["depth_mm"]
        data["dimensions"][0]["value_mm"] = 0.1
        self.assertTrue({"DIM.RANGE", "HOLE.DEPTH", "HOLE.THREAD_DEPTH"} <= self.codes(data))

    def test_multisheet_device_and_branched_network(self):
        data = self.electrical
        self.assertEqual(self.inspect(data)["facts"]["electrical"]["unused_terminals"], [["-X2", "02"]])
        data["wires"].append({"id": "W005", "from": ["-K1", "A2"], "to": ["-X2", "02"], "net": "CTRL_RETURN"})
        self.assertEqual(self.inspect(data, strict=True)["exit_code"], 0)
        data["wires"][-1].update(id="W001", net="another")
        self.assertTrue({"ID.DUPLICATE", "WIRE.NET"} <= self.codes(data))

    def test_wrong_terminal_and_netlist_cross_check(self):
        data = self.electrical
        data["wires"][0]["to"][1] = "A2"
        codes = self.codes(data, netlist=EXAMPLES / "netlist.xml")
        self.assertTrue({"WIRE.NET", "NETLIST.MISMATCH"} <= codes)
        data["wires"][0]["to"][1] = "unknown"
        self.assertIn("WIRE.TERMINAL", self.codes(data))
        data["wires"][0]["to"] = data["wires"][0]["from"]
        self.assertIn("WIRE.SELF", self.codes(data))

    def test_wrong_pages_ports_and_colors(self):
        data = self.electrical
        data["pages"][0].update(total=3, revision="B")
        data["devices"][0]["pages"].append("03")
        data["ports"][0].update(page="03", peer="lost", net="unknown")
        data["wires"][0].update(role="PE", insulation_color="BU")
        data["wires"][1].update(role="SIGNAL", insulation_color="GNYE")
        self.assertTrue(
            {
                "PAGE.TOTAL",
                "PAGE.REVISION",
                "DEVICE.PAGE",
                "PORT.PAGE",
                "PORT.NET",
                "PORT.MISSING",
                "PORT.PAIR",
                "WIRE.COLOR",
                "WIRE.PROTECTIVE_COLOR",
            }
            <= self.codes(data)
        )

    def test_special_conductor_requires_manual_review(self):
        self.electrical["wires"][0].update(role="PEN", insulation_color="GNYE")
        result = self.inspect(self.electrical, strict=True)
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("WIRE.COLOR", {f["code"] for f in result["findings"] if f["level"] == "manual"})

    def test_netlist_actual_pin_list_and_deduplication(self):
        path = self.path.with_suffix(".xml")
        path.write_text(
            """<export><components>
            <comp ref="R1"><units><unit><pins><pin num="1"/><pin num="2"/></pins></unit></units></comp>
            </components><nets>
            <net code="1" name="A"><node ref="R1" pin="1"/><node ref="R1" pin="1"/></net>
            <net code="2" name="B"><node ref="R1" pin="1"/><node ref="R1" pin="4"/></net>
            <net code="3" name="C"><node ref="J1" pin="1" pintype="passive+no_connect"/></net>
            </nets></export>""",
            encoding="utf-8",
        )
        result = check(path)
        codes = [f["code"] for f in result["findings"]]
        self.assertIn("XML.CONFLICT", codes)
        self.assertIn("XML.REPEATED", codes)
        self.assertEqual(codes.count("XML.SINGLE"), 1)
        self.assertEqual(codes.count("XML.TERMINAL"), 2)

    def test_invalid_netlist_input(self):
        path = self.path.with_suffix(".xml")
        for bad in ["<!DOCTYPE export><export/>", "<export/>", "not XML", "<svg/>"]:
            path.write_text(bad, encoding="utf-8")
            with self.assertRaises(ValueError):
                check(path)

    def test_cli_status_codes_and_utf8_redirection(self):
        self.mechanical["dimensions"][0]["shown"] = "35"
        self.inspect(self.mechanical)
        for path, expected in [
            (EXAMPLES / "mechanical.json", 0),
            (self.path, 1),
            (self.path.with_suffix(".dwg"), 2),
        ]:
            p = subprocess.run(
                [sys.executable, str(SCRIPTS / "gbcheck.py"), str(path), "--json"],
                capture_output=True,
                check=False,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            )
            self.assertEqual(p.returncode, expected, p.stderr)
            self.assertEqual(json.loads(p.stdout.decode("utf-8"))["exit_code"], expected)
