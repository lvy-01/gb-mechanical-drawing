#!/usr/bin/env python3
"""Look up a single general tolerance already specified by the drawing."""

import argparse
import json
import sys

sys.dont_write_bytecode = True
from gbdraw import configure_console
from gbdraw.cn_gb.rules import TABLES, tolerance


def main():
    configure_console()
    p = argparse.ArgumentParser(description="CN/GB 查图纸已指明的一般公差。特注、参考、理论正确尺寸不套用。")
    p.add_argument("kind", choices=TABLES, help="edge 为倒圆半径或倒角高度，angle 查角度偏差")
    p.add_argument("grade", help="尺寸 f/m/c/v，形位 H/K/L")
    p.add_argument(
        "length_mm", type=float, help="分段用长度 mm，角度输入短边或圆锥素线长度，详见 mechanical.md"
    )
    a = p.parse_args()
    try:
        result = tolerance(a.kind, a.grade, a.length_mm)
    except ValueError as exc:
        p.error(str(exc))
    print(json.dumps({**vars(a), **result}, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
