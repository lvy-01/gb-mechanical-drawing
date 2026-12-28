"""Exercise both installers in temporary directories, never in the user's real profile."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "gb-mechanical-drawing"
SKILL = ROOT / "skills" / NAME
PWSH = shutil.which("pwsh") or shutil.which("powershell.exe")
sys.path.insert(0, str(SKILL / "scripts"))
from gbdraw.resources import inventory


class Packaging(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "test 配置"
        self.target = self.home / "skills" / NAME
        self.env = {**os.environ, "CODEX_HOME": str(self.home)}
        self.env.pop("GB_DRAWING_STANDARDS_HOME", None)

    def invoke(self, *args, expected=0):
        result = subprocess.run(
            args, cwd=self.home.parent, capture_output=True, check=False, env=self.env, timeout=45
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout

    def test_inventory_and_personal_assets(self):
        full, _ = inventory(portable=False)
        portable, _ = inventory(portable=True)
        self.assertEqual(len(full), len(set(full)))
        self.assertEqual(set(full) - set(portable), {"assets/图框模板.dwg", "assets/散热器排版参考.png"})
        self.assertEqual((SKILL / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
        self.assertTrue(all("local" not in Path(path).parts for path in full))
        for f in (SKILL / "standards").glob("*/*/catalog.json"):
            self.assertIn(f.relative_to(SKILL).as_posix(), portable)
        for f in (SKILL / "scripts").rglob("*.py"):
            if ".venv" not in f.parts:
                self.assertIn(f.relative_to(SKILL).as_posix(), portable)

    def test_installed_links(self):
        files = set(inventory(portable=True)[0])
        for doc in (SKILL / x for x in files if x.endswith(".md")):
            links = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", doc.read_text(encoding="utf-8"))
            for target in links:
                if "://" not in target:
                    path = (doc.parent / target).resolve().relative_to(SKILL).as_posix()
                    self.assertIn(path, files, (doc, target))

    def test_full_install_check_only_idempotent_and_non_destructive(self):
        command = [sys.executable, ROOT / "install.py"]
        self.invoke(*command, "--check-only")
        self.assertFalse(self.home.exists())
        self.invoke(*command)
        self.assertEqual(
            {p.relative_to(self.target).as_posix() for p in self.target.rglob("*") if p.is_file()},
            set(inventory(portable=False)[0]),
        )
        original = self.target / "SKILL.md"
        local = self.target / "my.md"
        local.write_bytes(b"custom")
        self.invoke(*command)
        original.write_bytes(b"user edit")
        self.invoke(*command, expected=1)
        self.assertEqual(original.read_bytes(), b"user edit")
        self.assertEqual(local.read_bytes(), b"custom")
        self.assertFalse(list(self.target.parent.glob(".gb-drawing-*")))

    def test_portable_shell_and_installed_skill_uses_its_own_files(self):
        command = ["sh", ROOT / "install.sh"] if os.name != "nt" else [sys.executable, ROOT / "install.py"]
        parent = self.home / "other skills"
        command.extend(["--skills-root", parent, "--portable"])
        self.invoke(*command)
        self.invoke(*command)
        installed = parent / NAME
        self.assertFalse((installed / "assets").exists())
        self.assertFalse((installed / "standards/CN/GB/local").exists())
        env = json.loads(self.invoke(sys.executable, installed / "scripts/check.py", "--json"))
        self.assertEqual(env["profile"], "portable")
        self.invoke(sys.executable, installed / "scripts/check.py", "--personal", expected=2)
        self.invoke(
            sys.executable,
            installed / "scripts/gbcheck.py",
            installed / "examples/electrical.json",
            "--netlist",
            installed / "examples/netlist.xml",
            "--strict",
        )
        status = self.invoke(sys.executable, installed / "scripts/standards.py", "list", "--local", "--json")
        self.assertEqual(json.loads(status)["total"], 0)

    def test_hash_damage_and_use_of_out_of_tree_resources(self):
        self.invoke(sys.executable, ROOT / "install.py")
        file = self.target / "assets/散热器排版参考.png"
        file.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            inventory(self.target)
        index = self.target / "resources.json"
        old = json.loads(index.read_text(encoding="utf-8"))
        for name in ("../SKILL.md", "standards/CN/GB/local/raw.pdf", "assets/图框模板.dwg"):
            index.write_text(json.dumps({**old, "core": [*old["core"], name]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "不能分发"):
                inventory(self.target, portable=True)

    def test_deny_linked_parent(self):
        checkout = self.home.parent / "repo"
        command = [sys.executable, ROOT / "install.py", "--portable", "--skills-root", checkout / "skills"]
        self.invoke(*command)
        dest = checkout / "skills" / NAME
        external = self.home.parent / "external"
        (dest / "examples").rename(external)
        try:
            (dest / "examples").symlink_to(external, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            inventory(dest, portable=True)
        self.invoke(*command, expected=1)
        if PWSH:
            shutil.copy2(ROOT / "install.ps1", checkout / "install.ps1")
            self.invoke(PWSH, "-NoProfile", "-File", checkout / "install.ps1", "-Portable", expected=1)
            self.assertFalse(self.target.exists())

    @unittest.skipUnless(PWSH, "PowerShell not installed")
    def test_powershell_with_python_parity(self):
        command = [PWSH, "-NoProfile", "-File", ROOT / "install.ps1", "-Portable"]
        self.invoke(*command, "-CheckOnly")
        self.assertFalse(self.home.exists())
        self.invoke(*command)
        self.invoke(*command)
        self.invoke(sys.executable, ROOT / "install.py", "--portable")
        original = self.target / "SKILL.md"
        original.write_bytes(b"custom")
        self.invoke(*command, expected=1)
        self.assertEqual(original.read_bytes(), b"custom")

    def test_portable_archive_is_installable_and_has_no_personal_data(self):
        output = self.home.parent / "压缩包" / "gb-drawing.zip"
        command = [sys.executable, ROOT / "tools/package_skill.py", output]
        self.invoke(*command)
        before = output.read_bytes()
        self.invoke(*command, expected=2)
        self.assertEqual(before, output.read_bytes())
        target = self.home / "skills"
        with zipfile.ZipFile(output) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                set(archive.namelist()), {f"{NAME}/{name}" for name in inventory(portable=True)[0]}
            )
            archive.extractall(target)
        self.invoke(sys.executable, self.target / "scripts/check.py", "--portable")
        self.invoke(sys.executable, self.target / "scripts/standards.py", "show", "1804")

    def test_frame_will_not_overwrite_original(self):
        path = self.home.parent / "A3.svg"
        self.invoke(sys.executable, SKILL / "scripts/frame.py", "A3", "--svg", path)
        before = hashlib.sha256(path.read_bytes()).digest()
        self.invoke(sys.executable, SKILL / "scripts/frame.py", "A4", "--svg", path, expected=2)
        self.assertEqual(before, hashlib.sha256(path.read_bytes()).digest())
