#!/usr/bin/env python3
"""Offline auxiliary checks for drawing manifests, DXF and KiCad XML."""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from gbdraw import configure_console
from gbdraw.cn_gb import SYSTEM
from gbdraw.report import Report


def check(path, personal=False, strict=False, netlist=None, system=SYSTEM):
    if system != SYSTEM:
        raise ValueError(f"尚未实现 {system} 的校验，不会套用 {SYSTEM}。题录见 scripts/standards.py")
    report = Report()
    report.facts["system"] = system
    suffix = path.suffix.lower()
    report.facts["input"] = str(path)
    report.facts["personal"] = personal
    if netlist is not None and suffix != ".json":
        raise ValueError("--netlist 只与电气 JSON 清单配合使用")
    if suffix == ".json":
        from gbdraw.cn_gb.manifest import inspect_manifest

        data = inspect_manifest(path, report, personal)
        if netlist is not None:
            if data["kind"] != "electrical":
                raise ValueError("--netlist 只与电气 JSON 清单配合使用")
            from gbdraw.cn_gb.electrical import compare_netlist
            from gbdraw.kicad import inspect_netlist

            report.facts["compared_with"] = str(netlist)
            compare_netlist(data, inspect_netlist(netlist, report), report)
    elif suffix == ".xml":
        from gbdraw.kicad import inspect_netlist

        if personal:
            raise ValueError("--personal 仅针对个人机械图配置")
        inspect_netlist(path, report)
    elif suffix == ".dxf":
        from gbdraw.dxf import inspect_dxf

        inspect_dxf(path, report, personal)
    else:
        raise ValueError("支持 .json 清单、.dxf 图纸和 KiCad .xml 网表，其他格式见 references/validation.md")
    return report.result(strict)


def explain(result):
    """Include the exact cited editions for actionable findings, without fetching a PDF."""
    from gbdraw.catalog import catalogs, sections

    system = result["facts"]["system"]
    library = catalogs()[system]
    findings = [item for item in result["findings"] if item["level"] != "manual"]
    result["guidance"] = []
    for record in library["records"]:
        code = record["code"]
        checks = sorted({f["code"] for f in findings if code in f["basis"]})
        if checks:
            result["guidance"].append(
                {
                    "standard": code,
                    "checks": checks,
                    "official": record["official"],
                    "sections": sections(system, record),
                }
            )


def main():
    configure_console()
    parser = argparse.ArgumentParser(
        description="离线辅助校审。结果仅针对输入和已实现规则，不能证明完整国标符合性。"
    )
    parser.add_argument("file", type=Path, help="图纸 JSON 清单、KiCad XML 网表或 DXF")
    parser.add_argument("--system", default=SYSTEM, help="规则体系，目前实现 CN/GB")
    parser.add_argument("--personal", action="store_true", help="附加个人机械图配置")
    parser.add_argument("--netlist", type=Path, help="将电气清单各线端与 KiCad XML 网表比对")
    parser.add_argument("--strict", action="store_true", help="警告也返回 1，人工项目仍单列")
    parser.add_argument("--explain", action="store_true", help="附上错误、警告明确引用的本地标准段落")
    parser.add_argument("--json", action="store_true", help="输出机器可读的 JSON")
    args = parser.parse_args()
    try:
        result = check(args.file, args.personal, args.strict, args.netlist, args.system)
        if args.explain:
            explain(result)
        output = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) if args.json else None
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        if args.json:
            print(
                json.dumps({"status": "input_error", "exit_code": 2, "message": str(exc)}, ensure_ascii=False)
            )
        else:
            print(f"输入或依赖错误 · {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(output)
    else:
        for f in result["findings"]:
            print(f"{f['level']} {f['code']} · {f['path']} · {f['message']} [{f['basis']}]")
        for group in result.get("guidance", []):
            print(f"\n{group['standard']} · {', '.join(group['checks'])}")
            for section in group["sections"]:
                print(section["text"])
        c = result["counts"]
        print(f"辅助检查 · 错误 {c['error']} · 警告 {c['warning']} · 人工 {c['manual']} · 仅限已检查项")
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
