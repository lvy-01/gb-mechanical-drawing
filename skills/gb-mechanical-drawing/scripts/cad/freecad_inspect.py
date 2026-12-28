#!/usr/bin/env python3
"""Run the bundled read-only B-rep inspector inside FreeCAD's Python console."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_freecad(explicit):
    if explicit:
        resolved = shutil.which(explicit) or explicit
        path = Path(resolved).expanduser()
        if path.is_file():
            return str(path.resolve())
        raise FileNotFoundError(f"FreeCAD executable not found: {explicit}")
    for name in ("FreeCADCmd", "freecadcmd", "FreeCADCmd.exe", "freecad"):
        path = shutil.which(name)
        if path:
            return path
    mac_candidates = [
        Path("/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"),
        Path("/Applications/FreeCAD.app/Contents/MacOS/FreeCAD"),
    ]
    windows_candidates = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(key):
            windows_candidates.extend(
                sorted(Path(os.environ[key]).glob("FreeCAD*/bin/FreeCADCmd.exe"), reverse=True)
            )
    for path in mac_candidates + windows_candidates:
        if path.is_file():
            return str(path)
    raise FileNotFoundError("FreeCAD console unavailable. Supply --freecad /path/to/FreeCADCmd")


def inspect(args):
    source = Path(args.source).expanduser().resolve(strict=True)
    if not source.is_file() or source.suffix.lower() not in (".step", ".stp", ".fcstd"):
        raise ValueError("Source must be a STEP/STP or trusted native FCStd file")
    if source.suffix.lower() == ".fcstd":
        if bool(args.objects) == args.list_objects:
            raise ValueError("For FCStd use --list-objects or one or more --object names")
        if args.list_objects and (args.hidden or args.dxf):
            raise ValueError("--list-objects does not generate projections")
    elif args.objects or args.list_objects:
        raise ValueError("--object and --list-objects apply only to FCStd")
    if args.objects and len(set(args.objects)) != len(args.objects):
        raise ValueError("Duplicate object selection")
    output = Path(args.output_dir).expanduser()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output directory already exists: {output}")
    output = output.resolve()
    if not output.parent.is_dir():
        raise FileNotFoundError(f"Output parent directory does not exist: {output.parent}")

    executable = find_freecad(args.freecad)
    worker = Path(__file__).with_name("_freecad_worker.py").resolve()

    with tempfile.TemporaryDirectory(prefix="gbcad-freecad-") as tmp:
        staging = Path(tmp)
        job = {
            "source": str(source),
            "output": str(staging),
            "objects": args.objects or [],
            "list_objects": args.list_objects,
            "hidden": args.hidden,
            "dxf": args.dxf,
        }
        # Only the checked-in worker is executed. Input paths are passed as literal
        # data into that worker, never interpolated into shell commands.
        # ASCII escapes keep Unicode paths valid even on a FreeCAD console
        # configured with a Windows legacy input code page.
        command = (
            "import runpy; runpy.run_path("
            + ascii(str(worker))
            + ", init_globals={'JOB': "
            + ascii(job)
            + "})\n"
        )
        process = subprocess.run(
            [
                executable,
                "--console",
                "--safe-mode",
                "--user-cfg",
                str(staging / "user.cfg"),
                "--system-cfg",
                str(staging / "system.cfg"),
            ],
            input=command,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=args.timeout,
            check=False,
        )
        report_file = staging / "report.json"
        if process.returncode != 0 or not report_file.is_file():
            raise RuntimeError(
                f"FreeCAD did not produce a report (exit={process.returncode}):\n" + process.stdout[-6000:]
            )
        report = json.loads(report_file.read_text(encoding="utf-8"))
        files = [report_file]
        if report.get("views") is not None:
            preview = staging / "first-angle.svg"
            if not preview.is_file() or preview.stat().st_size == 0:
                raise RuntimeError("FreeCAD reported a projection without an SVG")
            files.append(preview)
            if report["views"].get("dxf_file"):
                dxf = staging / "first-angle.dxf"
                if not dxf.is_file() or dxf.stat().st_size == 0:
                    raise RuntimeError("FreeCAD reported a projection without a DXF")
                files.append(dxf)
        # Do not expose partial output from a failed FreeCAD run or overwrite
        # previously produced artifacts.
        output.mkdir()
        for file in files:
            with file.open("rb") as source_file, (output / file.name).open("xb") as target_file:
                shutil.copyfileobj(source_file, target_file)
        print(f"FreeCAD report: {output / 'report.json'} ({report['status']})")
        for issue in report.get("issues", []):
            print(issue, file=sys.stderr)
        return 1 if report["status"] == "review" else 0


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(
                encoding=stream.encoding if stream.isatty() else "utf-8", errors="backslashreplace"
            )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="STEP/STP or trusted FCStd")
    parser.add_argument("--output-dir", required=True, help="New output directory (must not exist)")
    parser.add_argument("--freecad", help="Explicit path to a FreeCAD console executable")
    parser.add_argument(
        "--object",
        dest="objects",
        action="append",
        help="FCStd internal object name; repeat to select multiple final shapes",
    )
    parser.add_argument(
        "--list-objects", action="store_true", help="List FCStd shape-bearing objects without projection"
    )
    parser.add_argument("--hidden", action="store_true", help="Include hidden lines in the geometry preview")
    parser.add_argument("--dxf", action="store_true", help="Also export unannotated TechDraw DXF geometry")
    parser.add_argument("--timeout", type=int, default=120, help="FreeCAD timeout in seconds")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        return inspect(args)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"FreeCAD inspection failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
