"""Catalog snapshot, local PDF integrity, import isolation and offline refresh tests."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/gb-mechanical-drawing"
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
from gbdraw.catalog import catalogs, document, fetch, sections, store_pdf, verify
from refresh_cn_catalog import parse_records, references


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"GB_DRAWING_STANDARDS_HOME": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.system, self.code = "CN/GB", "GB/T 1804-2000"
        # Isolated test bytes to exercise the file envelope, not a real standard.
        self.data = b"%PDF-1.4\n%test\n%%EOF\n"
        self.source = {
            "url": "https://example.invalid/reference.pdf",
            "note": "mock",
            "sha256": hashlib.sha256(self.data).hexdigest(),
        }

    def test_catalog_tracks_each_official_edition(self):
        all_systems = catalogs()
        self.assertTrue({"CN/GB", "INT/IEC", "INT/ISO", "JP/JIS", "US/ASME", "DE/DIN"} <= all_systems.keys())
        gb = all_systems["CN/GB"]
        ref = references()
        self.assertEqual({r["code"] for r in gb["records"]}, set(ref))
        for row in gb["records"]:
            self.assertTrue(sections("CN/GB", row), row["code"])
            self.assertEqual(row["guides"], ref[row["code"]]["guides"])
            self.assertEqual(row["source"], ref[row["code"]]["source"])
            self.assertTrue(row["official"].startswith("https://openstd.samr.gov.cn/"))
        self.assertGreater(len(gb["copies"]), 0)

    def test_offline_lookup_separates_editions_and_scopes(self):
        command = [sys.executable, str(SKILL / "scripts/standards.py"), "show"]
        for key, count in [("1804", 1), ("GB/T 4458.1-2002", 2), ("ISO 5455:1979", 0)]:
            out = subprocess.check_output(command + [key, "--json"])
            docs = json.loads(out)["records"]
            self.assertEqual(len(docs), 1)
            self.assertEqual(len(docs[0]["guidance"]), count)
        ambiguous = subprocess.run(command + ["5094.1", "--json"], capture_output=True, check=False)
        self.assertEqual(ambiguous.returncode, 2)
        self.assertIn("5094.1-2026", json.loads(ambiguous.stdout)["errors"][0])

    def test_date_missing_on_historical_entry(self):
        html = """<table><tr><td>1</td><td><a onclick="showInfo('00000000000000000000000000000000');">GB/T 9-1990</a></td>
               <td></td><td><span>采</span></td><td>教学 &amp; 示范</td><td>推标</td><td>废止</td>
               <td></td><td>1991-01-02 00:00:00.0</td><td>查看</td></tr></table>"""
        (row,) = parse_records(html)
        self.assertIsNone(row["issued"])
        self.assertEqual(row["effective"], "1991-01-02")
        self.assertTrue(row["adopted"])
        self.assertEqual(row["title"], "教学 & 示范")

    def test_unknown_input_and_broken_pdf_are_not_saved(self):
        target = document(self.system, self.code)
        for data in [b"<html>sign in</html>", b"%PDF-1.4 incomplete", self.data.replace(b"test", b"wrong")]:
            with self.assertRaises(ValueError):
                store_pdf(self.system, self.code, data, "fixture", "test", self.source)
            self.assertFalse(target.exists())

    def test_file_integrity_and_no_replace(self):
        result = store_pdf(self.system, self.code, self.data, "test", "fixture", self.source)
        self.assertEqual(result["sha256"], self.source["sha256"])
        path = Path(result["path"])
        self.assertTrue(path.is_relative_to(self.tmp.name))
        with self.assertRaises(ValueError):
            store_pdf(self.system, self.code, self.data, "test", "fixture", self.source)
        receipt = path.parent / "source.json"
        original = receipt.read_bytes()
        info = json.loads(original)
        info["system"] = "INT/IEC"
        receipt.write_text(json.dumps(info), encoding="utf-8")
        with self.assertRaises(ValueError):
            verify(self.system, self.code, self.source)
        receipt.write_bytes(original)
        path.write_bytes(b"%PDF-1.4\nother\n%%EOF")
        with self.assertRaises(ValueError):
            verify(self.system, self.code, self.source)

    @patch("gbdraw.catalog.urllib.request.urlopen")
    def test_fetch_is_pinned_and_idempotent(self, request):
        response = request.return_value.__enter__.return_value
        response.geturl.return_value = self.source["url"]
        response.read.return_value = self.data
        result = fetch(self.system, self.code, self.source)
        self.assertTrue(result["pinned"])
        self.assertEqual(result, fetch(self.system, self.code, self.source))
        request.assert_called_once()

    @patch("gbdraw.catalog.urllib.request.urlopen")
    def test_manual_copy_cannot_satisfy_another_pin(self, request):
        stored = store_pdf(self.system, self.code, self.data, "manual", "other")
        self.assertFalse(stored["pinned"])
        with self.assertRaises(ValueError):
            fetch(self.system, self.code, {**self.source, "sha256": "0" * 64})
        self.assertEqual(Path(stored["path"]).read_bytes(), self.data)
        request.assert_not_called()

    def test_filename_collision_rejected(self):
        folder = Path(self.tmp.name) / "INT/IEC"
        folder.mkdir(parents=True)
        spec = {
            "schema": 1,
            "checked": "2026-12-28",
            "system": "INT/IEC",
            "records": [
                {"code": code, "title": "ABC", "status": "题录参考", "official": "https://example.invalid/"}
                for code in ("IEC 1:2000", "IEC 1/2000")
            ],
        }
        (folder / "catalog.json").write_text(json.dumps(spec), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "冲突"):
            catalogs(Path(self.tmp.name))
