#!/usr/bin/env python3
"""Check installed resources and local capabilities, without launching a CAD engine."""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from gbdraw import configure_console
from gbdraw.resources import TOOLS, describe, environment


def main():
    configure_console()
    parser = argparse.ArgumentParser(description="检查技能资源和工具位置，不启动 CAD")
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--portable", action="store_true", help="仅检查开源包")
    profiles.add_argument("--personal", action="store_true", help="要求个人图框和样图存在且哈希正确")
    parser.add_argument(
        "--require",
        action="append",
        default=[],
        choices=(*TOOLS, "ezdxf"),
        help="仅指定的可选工具缺失时返回 1，可重复",
    )
    parser.add_argument("--core-console", type=Path, help="手动指定 accoreconsole.exe 文件")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = environment(True if args.portable else False if args.personal else None)
        if args.core_console:
            if not args.core_console.is_file():
                raise ValueError("指定的 AutoCAD 控制台文件不存在")
            result["tools"]["autocad-core"] = str(args.core_console.resolve())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"资源错误 · {exc}", file=sys.stderr)
        return 2
    missing = [name for name in args.require if not {**result["tools"], "ezdxf": result["ezdxf"]}[name]]
    result["missing_required"] = missing
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        describe(result)
        if missing:
            print("缺少指定能力 · " + ", ".join(missing))
    return int(bool(missing))


if __name__ == "__main__":
    sys.exit(main())
