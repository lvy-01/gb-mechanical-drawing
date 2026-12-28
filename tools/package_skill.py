#!/usr/bin/env python3
"""Build the standalone portable skill. No full-repository or PDF packing mode."""

import argparse
import io
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1] / "skills/gb-mechanical-drawing"
sys.path.insert(0, str(SKILL / "scripts"))
from gbdraw import configure_console
from gbdraw.catalog import catalogs
from gbdraw.resources import inventory


def build():
    names, _ = inventory(SKILL, portable=True)
    catalogs()
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for name in sorted(names):
            if Path(name).suffix.lower() in (".pdf", ".dwg", ".png", ".ttf", ".otf", ".shx"):
                raise ValueError(f"精简包不分发素材或标准原件 {name}")
            item = ZipInfo(f"{SKILL.name}/{name}")
            item.create_system = 3
            data = (SKILL / name).read_bytes()
            executable = data.startswith(b"#!")
            item.external_attr = (0o100755 if executable else 0o100644) << 16
            archive.writestr(item, data, compress_type=ZIP_DEFLATED)
    return output.getvalue()


def main():
    configure_console()
    p = argparse.ArgumentParser(description="用公开资源清单打包独立技能，不包含个人素材、字体或 PDF")
    p.add_argument("output", type=Path, help="要新建的 .zip 文件")
    args = p.parse_args()
    if args.output.suffix.lower() != ".zip":
        p.error("请指定 .zip 文件")
    try:
        payload = build()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as out:
            out.write(payload)
    except (OSError, ValueError, KeyError) as exc:
        p.error(str(exc))
    print(f"已生成 {args.output}")


if __name__ == "__main__":
    main()
