#!/usr/bin/env python3
"""Build a candidate CN/GB metadata snapshot from linked editions and public SAMR records.

Never downloads a standard text, changes selected editions or overwrites the checked-in snapshot.
A failed/partial query leaves only the scratch cache and exits nonzero.
"""

import argparse
import html
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

GB = Path(__file__).resolve().parents[1] / "skills/gb-mechanical-drawing/standards/CN/GB"
BASE = "https://openstd.samr.gov.cn/bzgk/std/"
LINK = re.compile(r"\[(GB/T [\d.]+-\d{4})[^\]]*\]\((https://(?:open)?std\.samr\.gov\.cn/[^)]+)\)")


def references():
    selected = {}
    for doc in sorted(GB.glob("*.md")):
        for code, link in LINK.findall(doc.read_text(encoding="utf-8")):
            row = selected.setdefault(code, {"source": link, "guides": []})
            if doc.name not in row["guides"]:
                row["guides"].append(doc.name)
    if not selected:
        raise ValueError("没有找到带官方链接和版次的国家标准")
    return selected


def parse_records(markup):
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", markup, re.DOTALL | re.IGNORECASE):
        match = re.search(r"showInfo\('([A-Fa-f0-9]{32})'\)", row)
        cells = [
            html.unescape(" ".join(re.sub("<[^>]+>", "", cell).split()))
            for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.DOTALL | re.IGNORECASE)
        ]
        if not match or len(cells) != 10:
            continue
        _, code, language, adopted, title, _, status, issued, effective, _ = cells
        if language or not code.startswith("GB/T "):
            continue
        yield {
            "code": code,
            "title": title,
            "status": status,
            "issued": issued[:10] or None,
            "effective": effective[:10],
            "adopted": adopted == "采",
            "official": BASE + "newGbInfo?hcno=" + match[1],
        }


def main():
    parser = argparse.ArgumentParser(description="按指南所列版本更新中国国标题录候选，写到新文件供复核")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cache", type=Path, required=True, help="本次采集专用临时目录，中断后可接续")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("输出已存在，请换新路径")
    args.cache.mkdir(exist_ok=True, parents=True)
    links = references()
    results = {}
    for code in links:
        if code in results:
            continue
        number = code.split()[1]
        family = number.split(".")[0] + "." if "." in number else number
        for search in dict.fromkeys((family, number)):
            cache = args.cache / (search + ".json")
            if not cache.exists():
                params = urllib.parse.urlencode(
                    {"p.p1": 0, "p.p2": search, "p.p90": "circulation_date", "p.p91": "desc"}
                )
                uri = BASE + "std_list?" + params
                print("读取", uri, flush=True)
                with urllib.request.urlopen(uri, timeout=30) as response:
                    rows = list(parse_records(response.read().decode("utf-8")))
                if not rows:
                    raise SystemExit(f"{code} 未能解析有效题录，请检查网页格式与服务状态")
                cache.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
                time.sleep(1.5)
            for row in json.loads(cache.read_text(encoding="utf-8")):
                if row["code"] in links:
                    results[row["code"]] = {**row, **links[row["code"]], "issued": row["issued"] or None}
            if code in results:
                break
    missing = links.keys() - results.keys()
    if missing:
        raise SystemExit(f"存在待核实的未匹配版次 {sorted(missing)}，原目录未修改")
    snapshot = {
        "schema": 1,
        "system": "CN/GB",
        "name": "中国国家标准",
        "checked": date.today().isoformat(),
        "records": [results[code] for code in sorted(results)],
    }
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(snapshot, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(len(results), "条题录，请核对版次、实施日期、采标关系及本地规则后再合并")


if __name__ == "__main__":
    main()
