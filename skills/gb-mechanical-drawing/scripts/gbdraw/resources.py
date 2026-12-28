"""Package contents and non-launching CAD discovery shared by installation and checks."""

import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Commands and common macOS bundles / Windows Program Files paths. Path first,
# including case-sensitive Linux installations and AppImage wrappers.
TOOLS = {
    "freecad": (
        ("FreeCADCmd", "freecadcmd", "freecad"),
        ("FreeCAD.app/Contents/Resources/bin/freecadcmd", "FreeCAD.app/Contents/MacOS/FreeCAD"),
        "FreeCAD*/bin/FreeCADCmd.exe",
    ),
    "blender": (
        ("blender",),
        ("Blender.app/Contents/MacOS/Blender",),
        "Blender Foundation/Blender */blender.exe",
    ),
    "librecad": (("librecad",), ("LibreCAD.app/Contents/MacOS/LibreCAD",), "LibreCAD*/LibreCAD.exe"),
    "qcad": (("qcad",), ("QCAD.app/Contents/MacOS/QCAD",), "QCAD*/qcad.exe"),
    "openscad": (("openscad",), ("OpenSCAD.app/Contents/MacOS/OpenSCAD",), "OpenSCAD*/openscad.exe"),
    "kicad": (("kicad-cli",), ("KiCad/KiCad.app/Contents/MacOS/kicad-cli",), "KiCad/*/bin/kicad-cli.exe"),
    "qelectrotech": (
        ("qelectrotech",),
        ("QElectroTech.app/Contents/MacOS/QElectroTech",),
        "QElectroTech*/bin/qelectrotech.exe",
    ),
    "autocad-core": (("accoreconsole",), (), "Autodesk/AutoCAD */accoreconsole.exe"),
}


def regular_file(root, name):
    """Allow no symlink/junction below a chosen root, including parents of a leaf."""
    current = root
    for part in Path(name).parts:
        current = current / part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            return False
    return current.is_file() and current.resolve().is_relative_to(root.resolve())


def inventory(root=ROOT, portable=None):
    """Return only distributable, physically present files. Do not install caches or local outputs."""
    spec = json.loads((root / "resources.json").read_text(encoding="utf-8"))
    assets = spec["personal"]
    if portable is None:
        portable = not any((root / name).exists() for name in assets)
    entries = list(spec["core"]) + ([] if portable else list(assets))
    for name in entries:
        path = root / name
        if (
            Path(name).is_absolute()
            or ".." in Path(name).parts
            or "\\" in name
            or "local" in Path(name).parts
            or (portable and name.startswith("assets/"))
        ):
            raise ValueError(f"不能分发此路径 {name}")
        if not regular_file(root, name) or not path.stat().st_size:
            raise ValueError(f"缺少资源、文件为空或含链接 {name}")
        if name in assets and hashlib.sha256(path.read_bytes()).hexdigest() != assets[name]:
            raise ValueError(f"个人资源 SHA256 不符 {name}")
    return entries, portable


def locate(name):
    commands, bundles, windows = TOOLS[name]
    for command in commands:
        found = shutil.which(command)
        if found:
            return found
    if sys.platform == "darwin":
        for folder in (Path("/Applications"), Path.home() / "Applications"):
            for bundle in bundles:
                path = folder / bundle
                if path.is_file() and os.access(path, os.X_OK):
                    return str(path)
    if os.name == "nt":
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.getenv(key):
                for path in sorted(Path(os.environ[key]).glob(windows), reverse=True):
                    if path.is_file():
                        return str(path)
    return None


def _font_candidate():
    # fc-match always falls back to another font. Only accept identified matches.
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            result = subprocess.run(
                [fc_list, ":", "family", "file"],
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
            for line in result.stdout.splitlines():
                if "hyswlongfangsong" in line.casefold() or "汉仪长仿宋" in line:
                    return line
        except (OSError, subprocess.TimeoutExpired):
            pass
    paths = [Path.home() / p for p in ("Library/Fonts", ".local/share/fonts", ".fonts")]
    paths += [Path("/Library/Fonts"), Path("/usr/share/fonts")]
    if os.name == "nt":
        paths.extend(
            Path(os.environ[key]) / sub
            for key, sub in (("WINDIR", "Fonts"), ("LOCALAPPDATA", "Microsoft/Windows/Fonts"))
            if key in os.environ
        )
    for folder in paths:
        for path in folder.glob("*"):
            if path.name.casefold() == "hyswlongfangsong.ttf" and path.is_file():
                return str(path)
    return None


def environment(portable=None):
    entries, portable = inventory(portable=portable)
    return {
        "platform": platform.system(),
        "python": platform.python_version(),
        "skill": str(ROOT),
        "profile": "portable" if portable else "full",
        "resources": len(entries),
        "tools": {name: locate(name) for name in TOOLS},
        "ezdxf": importlib.util.find_spec("ezdxf") is not None,
        "font_candidate": None if portable else _font_candidate(),
    }


def describe(info):
    print(
        f"{info['platform']} · Python {info['python']} · {info['profile']} · {info['resources']} 个资源已检查"
    )
    for name, path in info["tools"].items():
        print(f"{name}  {path or '未发现'}")
    print("ezdxf  " + ("可定位" if info["ezdxf"] else "未发现，仅 DXF 检查用到"))
    if info["profile"] == "full":
        print("个人图框与样图 SHA256 一致，长仿宋候选  " + (info["font_candidate"] or "未发现"))
    print("只检查资源和程序位置。原生打开、字体、可编辑性及打印仍需在目标引擎验证。")
