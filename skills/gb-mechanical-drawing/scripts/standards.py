#!/usr/bin/env python3
"""Find local rules and versioned originals. Only 'fetch' connects to external servers."""

import argparse
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
from gbdraw import configure_console
from gbdraw.catalog import (
    MAX_BYTES,
    STANDARDS,
    catalogs,
    document,
    fetch,
    sections,
    store_pdf,
    verify,
)


def run(args):
    library = catalogs()
    selected = [args.system] if args.system else list(library)
    if args.system and args.system not in library:
        raise ValueError("未知体系，可用 " + ", ".join(library))
    rows, errors = [], []
    count = 0
    if args.command == "show":
        matches = [
            (system, r["code"])
            for system in selected
            for r in library[system]["records"]
            if args.key.casefold() in (r["code"] + " " + r["title"]).casefold()
        ]
        exact = [m for m in matches if m[1].casefold() == args.key.casefold()]
        if len(exact or matches) != 1:
            raise ValueError(
                "请用 list 查到唯一版次后再 show。匹配项 " + ", ".join(code for _, code in matches)
            )
        chosen = (exact or matches)[0]
    for system in selected:
        catalog = library[system]
        for record in catalog["records"]:
            code = record["code"]
            pinned = catalog["copies"].get(code)
            if args.command == "show":
                if (system, code) != chosen:
                    continue
            elif args.command in ("fetch", "import-pdf"):
                if args.all and not pinned:
                    continue
                if not args.all and args.key != code:
                    continue
            elif args.key and args.key.casefold() not in (code + " " + record["title"]).casefold():
                continue
            if args.local and not document(system, code).exists():
                continue
            try:
                if args.command == "fetch":
                    if count and not document(system, code).exists():
                        time.sleep(1.5)
                    count += 1
                    local = fetch(system, code, pinned)
                elif args.command == "import-pdf":
                    if args.file.stat().st_size > MAX_BYTES:
                        raise ValueError("文件超过 128 MiB")
                    local = store_pdf(
                        system,
                        code,
                        args.file.read_bytes(),
                        args.source,
                        "手动导入，请核对版次、修改单和授权",
                    )
                elif args.command == "verify" or args.local or args.key:
                    local = verify(system, code, pinned)
                else:
                    local = None
                pdf = document(system, code) / "document.pdf"
                guidance = sections(system, record) if args.command in ("show", "verify") else []
                if args.command in ("show", "verify") and record.get("guides") and not guidance:
                    raise ValueError(f"{code} 缺少离线说明章节")
                rows.append(
                    dict(
                        system=system,
                        checked=catalog["checked"],
                        **record,
                        guidance=guidance if args.command == "show" else [],
                        reference_note=pinned["note"] if pinned else None,
                        rules=[str(STANDARDS / system / doc) for doc in record.get("guides", [])],
                        available=bool(pinned),
                        local=local,
                        pdf=str(pdf) if pdf.is_file() else None,
                    )
                )
            except (ValueError, KeyError, OSError) as exc:
                errors.append(f"{system} {code} · {exc}")
    if args.command in ("import-pdf", "fetch") and not rows and not errors:
        raise ValueError("没有匹配记录，fetch 或 import-pdf 需要完整标准号及版次")
    return {
        "records": rows,
        "total": len(rows),
        "local_count": sum(bool(row["pdf"]) for row in rows),
        "available_count": sum(row["available"] for row in rows),
        "errors": errors,
    }


def main():
    configure_console()
    parser = argparse.ArgumentParser(description="跨体系离线题录与本地 PDF。仅 fetch 联网，不会上传文件")
    parser.add_argument("command", choices=("list", "show", "verify", "fetch", "import-pdf"))
    parser.add_argument("key", nargs="?", help="list 可搜关键词，获取或导入使用完整编号，如 'GB/T 1804-2000'")
    parser.add_argument("--system", help="体系，如 CN/GB、INT/ISO、INT/IEC")
    parser.add_argument("--local", action="store_true", help="只显示本地原件")
    parser.add_argument("--all", action="store_true", help="下载指定体系已核对指纹的直连文件")
    parser.add_argument("--file", type=Path, help="要导入的已获授权 PDF")
    parser.add_argument("--source", help="导入来源描述，不填密钥或登录信息")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_intermixed_args()
    if args.command == "show" and (not args.key or args.local):
        parser.error("show 需要唯一编号或关键词，不与 --local 同用")
    if args.command in ("fetch", "import-pdf") and (
        not args.system or bool(args.key) == args.all or args.local
    ):
        parser.error("选择 --system 和一个完整编号，或使用 fetch --all")
    if args.command == "import-pdf" and (not args.file or not args.source or args.all):
        parser.error("import-pdf 需要完整编号、--file 与 --source")
    if args.command != "fetch" and args.all:
        parser.error("--all 仅限 fetch")
    try:
        result = run(args)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        if args.json:
            print(json.dumps({"errors": [str(exc)]}, ensure_ascii=False))
        else:
            print(str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if args.command != "verify" or args.key or args.local:
            for row in result["records"]:
                print(f"{row['system']}  {row['code']}  {row['status']}  {row['title']}")
                if row["pdf"]:
                    print(f"  {row['pdf']}")
                if args.key:
                    print(f"  {row['official']}")
                    for path in row["rules"]:
                        print(f"  {path}")
                if args.command == "show":
                    if row.get("effective"):
                        print(f"实施 {row['effective']} · 状态核对 {row['checked']}")
                    if row["reference_note"]:
                        print("参考副本 · " + row["reference_note"])
                    if not row["guidance"]:
                        print("仅收录题录，未展开本体系的规则。")
                    for section in row["guidance"]:
                        print("\n" + section["text"])
        for error in result["errors"]:
            print(error, file=sys.stderr)
        print(
            f"题录 {result['total']} · 可取参考副本 {result['available_count']} · 本地 PDF {result['local_count']} · 异常 {len(result['errors'])}"
        )
    return int(bool(result["errors"]))


if __name__ == "__main__":
    sys.exit(main())
