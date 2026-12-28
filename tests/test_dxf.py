"""Optional DXF integration tests using generated native CAD entities."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/gb-mechanical-drawing/scripts"))
from gbdraw.dxf import inspect_dxf
from gbdraw.report import Report

try:
    import ezdxf
except ImportError:
    ezdxf = None


@unittest.skipIf(ezdxf is None, "optional ezdxf dependency is not installed")
class DxfTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "零件.dxf"
        self.doc = ezdxf.new("R2010")
        self.doc.units = 4
        self.doc.styles.new("GBFont", dxfattribs={"font": "hyswlongfangsong.ttf"})
        self.doc.dimstyles.new(
            "GBDim",
            dxfattribs={
                "dimtxsty": "GBFont",
                "dimdec": 1,
                "dimzin": 0,
                "dimdsep": 46,
                "dimlfac": 1,
                "dimlunit": 2,
            },
        )
        self.doc.layers.new("Outline", dxfattribs={"lineweight": 50})
        self.doc.layers.new("Dimensions", dxfattribs={"lineweight": 25})
        self.model = self.doc.modelspace()

    def dimension(self, layout=None, *, text="<>", override=None):
        target = self.model if layout is None else layout
        dimension = target.add_linear_dim(
            base=(0, 10),
            p1=(0, 0),
            p2=(30, 0),
            dimstyle="GBDim",
            text=text,
            override=override,
            dxfattribs={"layer": "Dimensions"},
        )
        dimension.render()
        return dimension.dimension

    def inspect(self, personal=False, fmt="asc"):
        self.doc.saveas(self.path, fmt=fmt)
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        report = Report()
        inspect_dxf(self.path, report, personal)
        self.assertEqual(before, hashlib.sha256(self.path.read_bytes()).hexdigest())
        # A real consumer expects strict JSON, not numpy values, Vec3s or NaN.
        json.dumps(report.result(), allow_nan=False)
        return report, report.facts["dxf"]

    def codes(self, report, level=None):
        return {item["code"] for item in report.findings if level is None or item["level"] == level}

    def test_model_dimension_styles_blocks_and_no_written_input(self):
        self.model.add_line((0, 0), (30, 0), dxfattribs={"layer": "Outline"})
        self.dimension()
        for name in ("GB_A3", "GB_TITLE"):
            block = self.doc.blocks.new(name)
            block.add_text(name, dxfattribs={"style": "GBFont"})
            self.model.add_blockref(name, (0, 0), dxfattribs={"layer": "Outline"})
        report, facts = self.inspect(personal=True)
        self.assertEqual(4, facts["insunits"])
        self.assertEqual(1, facts["native_dimension_count"])
        self.assertEqual(30, facts["dimensions"][0]["measurement"])
        self.assertEqual(["30.0"], facts["dimensions"][0]["geometry_texts"])
        self.assertEqual(1, facts["dimensions"][0]["effective_style"]["dimdec"])
        self.assertEqual(["gb_a3", "gb_title"], facts["used_blocks"])
        self.assertEqual(2, len(facts["frame_references"]))
        self.assertEqual({"25": 1, "50": 3, "-1": 2}, facts["lineweight_code_counts"])
        self.assertEqual(set(), self.codes(report, "error"))
        self.assertEqual(set(), self.codes(report, "warning"))
        self.assertIn("DXF.PLOT_REVIEW", self.codes(report, "manual"))

    def test_numeric_override_and_style_override(self):
        original = self.dimension(text="40.0")
        edited = self.dimension(override={"dimdec": 2, "dimzin": 8, "dimlfac": 2.0})
        original.dxf.actual_measurement = 42.0
        report, facts = self.inspect(personal=True)
        codes = self.codes(report, "warning")
        self.assertIn("DXF.DIM_OVERRIDE", codes)
        self.assertIn("DXF.DIM_NUMERIC_OVERRIDE", codes)
        self.assertIn("DXF.DIM_CACHE", codes)
        self.assertIn("DXF.PERSONAL_STYLE", codes)
        records = {fact["path"].rsplit("#", 1)[1]: fact for fact in facts["dimensions"]}
        self.assertEqual("40.0", records[original.dxf.handle]["text"])
        self.assertEqual(2.0, records[edited.dxf.handle]["effective_style"]["dimlfac"])

    def test_stale_automatic_graphics_cache_is_reported(self):
        edited = self.dimension()
        edited.dxf.defpoint3 = (40, 0, 0)
        report, facts = self.inspect()
        self.assertIn("DXF.DIM_GRAPHICS_CACHE", self.codes(report, "warning"))
        self.assertEqual(40.0, facts["dimensions"][0]["measurement"])
        self.assertEqual(["30.0"], facts["dimensions"][0]["geometry_texts"])

    def test_general_check_does_not_apply_personal_font_or_precision(self):
        self.dimension(override={"dimdec": 4})
        self.model.add_text("A", dxfattribs={"style": "Standard"})
        self.model.add_line((0, 0), (1, 1), dxfattribs={"lineweight": 35})
        general, _ = self.inspect()
        personal, _ = self.inspect(personal=True)
        self.assertFalse(any(code.startswith("DXF.PERSONAL") for code in self.codes(general)))
        self.assertTrue(
            {"DXF.PERSONAL_STYLE", "DXF.PERSONAL_FONT", "DXF.PERSONAL_LINEWEIGHT"}.issubset(
                self.codes(personal)
            )
        )

    def test_lineweight_series_uses_plotted_curves(self):
        self.doc.layers.new("Construction", dxfattribs={"lineweight": 9, "plot": 0})
        self.model.add_line((0, 0), (10, 0), dxfattribs={"layer": "Construction"})
        self.model.add_line((0, 0), (10, 0), dxfattribs={"lineweight": 35})
        report, _ = self.inspect()
        self.assertNotIn("DXF.LINEWEIGHT_SERIES", self.codes(report))
        self.model.add_line((0, 1), (10, 1), dxfattribs={"lineweight": 9})
        report, _ = self.inspect()
        self.assertIn("DXF.LINEWEIGHT_SERIES", self.codes(report, "warning"))

    def test_paperspace_block_units_and_definition_measurement(self):
        self.doc.units = 1
        block = self.doc.blocks.new("Part")
        self.dimension(block, text="40.0")
        self.model.add_blockref("Part", (10, 20), dxfattribs={"xscale": 2.0, "yscale": 2.0})
        self.model.add_blockref("Part", (50, 20))
        self.dimension(self.doc.layout(), override={"dimdec": 2, "dimlfac": -2.0})
        report, facts = self.inspect(personal=True)
        self.assertEqual(2, facts["native_dimension_count"])
        self.assertEqual(
            {"block_definition", "paperspace"}, {record["scope"] for record in facts["dimensions"]}
        )
        self.assertIn("DXF.UNIT", self.codes(report))
        self.assertNotIn("DXF.DIM_NUMERIC_OVERRIDE", self.codes(report))
        self.assertNotIn("DXF.PERSONAL_STYLE", self.codes(report))

    def test_unknown_unit_and_exploded_graphics(self):
        self.doc.units = 0
        self.model.add_line((0, 0), (30, 0))
        self.model.add_text("30.0")
        report, facts = self.inspect()
        self.assertEqual(0, facts["native_dimension_count"])
        self.assertTrue({"DXF.NO_DIMENSIONS", "DXF.UNIT"}.issubset(self.codes(report, "manual")))

    def test_angular_and_special_dimensions_skip_personal_linear_style(self):
        angular = self.model.add_angular_dim_3p(
            base=(5, 5),
            center=(0, 0),
            p1=(10, 0),
            p2=(0, 10),
            dimstyle="GBDim",
            override={"dimdec": 5},
        )
        angular.render()
        self.dimension(text="2×<>", override={"dimdec": 3})
        self.dimension(override={"dimtol": 1, "dimdec": 3})
        report, facts = self.inspect(personal=True)
        angular_record = next(fact for fact in facts["dimensions"] if fact["type"] == "angular_3point")
        self.assertAlmostEqual(90, angular_record["measurement"])
        self.assertEqual("degree", angular_record["measurement_unit"])
        self.assertNotIn("DXF.PERSONAL_STYLE", self.codes(report))

    def test_binary_dxf_radial_ordinate_and_arc_length_types(self):
        for dim in (
            self.model.add_diameter_dim((0, 0), radius=5, angle=45, dimstyle="GBDim"),
            self.model.add_radius_dim((0, 0), radius=5, angle=45, dimstyle="GBDim"),
            self.model.add_ordinate_x_dim((10, 7), offset=(0, 5), dimstyle="GBDim"),
            self.model.add_arc_dim_3p(base=(0, 15), center=(0, 0), p1=(10, 0), p2=(0, 10), dimstyle="GBDim"),
        ):
            dim.render()
        report, facts = self.inspect(fmt="bin")
        records = {fact["type"]: fact for fact in facts["dimensions"]}
        self.assertAlmostEqual(10, records["diameter"]["measurement"])
        self.assertAlmostEqual(5, records["radius"]["measurement"])
        self.assertAlmostEqual(10, records["ordinate"]["measurement"][0])
        self.assertIsNone(records["arc_length"]["measurement"])
        self.assertIn("DXF.MEASUREMENT", self.codes(report, "manual"))

    def test_external_reference_and_unused_block(self):
        unused = self.doc.blocks.new("Unused")
        self.dimension(unused, text="incorrect")
        self.doc.add_xref_def("/missing/not-to-open.dxf", "Remote")
        self.model.add_blockref("Remote", (0, 0))
        report, facts = self.inspect()
        self.assertEqual(0, facts["native_dimension_count"])
        self.assertIn("DXF.XREF", self.codes(report, "manual"))
        self.assertNotIn("DXF.DIM_OVERRIDE", self.codes(report))

    def test_invalid_dxf_raises_value_error(self):
        self.path.write_text("not a DXF", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "无法读取 DXF"):
            inspect_dxf(self.path, Report())

    def test_r12_does_not_guess_unit(self):
        self.doc = ezdxf.new("R12")
        self.doc.modelspace().add_line((0, 0), (30, 0))
        report, facts = self.inspect()
        self.assertIsNone(facts["insunits"])
        self.assertIn("DXF.UNIT", self.codes(report, "manual"))


if __name__ == "__main__":
    unittest.main()
