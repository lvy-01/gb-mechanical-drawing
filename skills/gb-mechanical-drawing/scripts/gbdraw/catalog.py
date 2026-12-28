"""Offline catalog and local-only PDF storage for versioned standards."""

import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from hashlib import sha256
from pathlib import Path

from .fields import load_json
from .resources import ROOT

STANDARDS = ROOT / "standards"
MAX_BYTES = 128 * 1024 * 1024


def filename(code):
    # No user-supplied path components. On Windows colon and slash are illegal.
    return re.sub("[^A-Za-z0-9._-]+", "-", code).strip(".-")


def catalogs(root=STANDARDS):
    data = {}
    for path in sorted(root.glob("*/*/catalog.json")):
        catalog = load_json(path)
        system = catalog["system"]
        if (
            catalog["schema"] != 1
            or not re.fullmatch("[A-Z]{2,3}/[A-Z0-9_-]+", system)
            or system != path.parent.relative_to(root).as_posix()
            or not catalog["records"]
        ):
            raise ValueError(f"标准体系路径、版本或记录异常 {path}")
        date.fromisoformat(catalog["checked"])
        targets = set()
        for record in catalog["records"]:
            stem = filename(record["code"]).casefold()
            if not stem or stem in targets:
                raise ValueError(f"{path} 标准编号或存储名冲突 {record['code']}")
            targets.add(stem)
            if not record["title"] or not record["status"] or not record["official"].startswith("https://"):
                raise ValueError(f"{path} 题录资料不全 {record['code']}")
            if system == "CN/GB":
                effective = date.fromisoformat(record["effective"])
                if record["issued"] and date.fromisoformat(record["issued"]) > effective:
                    raise ValueError(f"日期颠倒 {record['code']}")
                if not record["guides"]:
                    raise ValueError(f"缺本地规则入口 {record['code']}")
            for guide in record.get("guides", []):
                if Path(guide).name != guide or not (path.parent / guide).is_file():
                    raise ValueError(f"本地规则入口无效 {guide}")
        sources = path.with_name("sources.json")
        copies = load_json(sources) if sources.is_file() else {}
        if not isinstance(copies, dict) or not copies.keys() <= {r["code"] for r in catalog["records"]}:
            raise ValueError(f"存在未收录的原件 {sources}")
        for code, source in copies.items():
            if (
                not re.fullmatch("[a-f0-9]{64}", source["sha256"])
                or not source["note"]
                or not source["url"].startswith("https://")
                or source["pages"] < 1
            ):
                raise ValueError(f"原件来源记录不完整 {code}")
        catalog["copies"] = copies
        data[system] = catalog
    if not data:
        raise ValueError("标准目录为空")
    return data


def local_root():
    """An installed skill may read the workspace's copies without bundling them."""
    return Path(os.getenv("GB_DRAWING_STANDARDS_HOME") or STANDARDS).expanduser()


def document(system, code):
    return local_root() / system / "local" / filename(code)


def _pdf_digest(data):
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise ValueError("仅接受不超过 128 MiB 且有 PDF 文件头和结束标记的文件，请核实是否为验证页或残缺下载")
    return sha256(data).hexdigest()


def verify(system, code, pinned):
    folder = document(system, code)
    if not folder.exists() and not folder.is_symlink():
        return None
    pdf, receipt = folder / "document.pdf", folder / "source.json"
    if any(p.is_symlink() for p in (folder, pdf, receipt)) or pdf.stat().st_size > MAX_BYTES:
        raise ValueError(f"原件路径异常或文件过大 {folder}")
    record = load_json(receipt)
    digest = _pdf_digest(pdf.read_bytes())
    if (record["system"], record["code"], record["sha256"], record["bytes"]) != (
        system,
        code,
        digest,
        pdf.stat().st_size,
    ):
        raise ValueError(f"本地 PDF 与登记不符 {folder}")
    if record.get("pinned") and (not pinned or digest != pinned["sha256"]):
        raise ValueError(f"本地 PDF 与来源目录指纹不符 {folder}")
    return dict(record, path=str(pdf))


def store_pdf(system, code, data, source, note, pinned=None):
    digest = _pdf_digest(data)
    if pinned and digest != pinned["sha256"]:
        raise ValueError(f"{code} 内容与已核对的来源指纹不符，未保存")
    target = document(system, code)
    if target.exists() or target.is_symlink():
        raise ValueError(f"保留已有原件 {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    receipt = {
        "system": system,
        "code": code,
        "sha256": digest,
        "bytes": len(data),
        "acquired": date.today().isoformat(),
        "source": source,
        "note": note,
        "pinned": bool(pinned),
    }
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "record"
        stage.mkdir()
        (stage / "document.pdf").write_bytes(data)
        (stage / "source.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(target)
    return verify(system, code, pinned)


def fetch(system, code, pinned):
    if not pinned:
        raise ValueError(f"{code} 没有已核对的直连副本，请通过题录中的官方入口取得已授权原件")
    found = verify(system, code, pinned)
    if found:
        if found["sha256"] != pinned["sha256"]:
            raise ValueError(f"{code} 已有其他来源副本，指纹与下载清单不同，已保留原件")
        return found
    url = pinned["url"]
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("原件来源需使用 HTTPS")
    try:
        with urllib.request.urlopen(url, timeout=45) as response:
            if urllib.parse.urlsplit(response.geturl()).scheme != "https":
                raise ValueError("来源重定向到非 HTTPS 站点")
            data = response.read(MAX_BYTES + 1)
    except urllib.error.URLError as exc:
        # Homebrew Python may lack intermediates held by the macOS trust store.
        # System curl still verifies the certificate. Keep the content pin below.
        if sys.platform != "darwin" or not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
        response = subprocess.run(
            [
                "/usr/bin/curl",
                "-q",
                "-fsSL",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--max-time",
                "45",
                "--max-filesize",
                str(MAX_BYTES),
                url,
            ],
            capture_output=True,
            check=False,
        )
        if response.returncode:
            raise ValueError(response.stderr.decode("utf-8", "replace").strip()) from exc
        data = response.stdout
    return store_pdf(system, code, data, url, pinned["note"], pinned)


def sections(system, record, root=STANDARDS):
    """Extract only the tagged Markdown sections for one precise edition."""
    result = []
    for guide in record.get("guides", []):
        lines = (root / system / guide).read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            marker = re.fullmatch(r"<!-- standards (.+?) -->", line)
            if not marker or record["code"] not in marker[1].split(" | "):
                continue
            if not i or not re.match(r"^#{2,4} ", lines[i - 1]):
                raise ValueError(f"{guide} 第 {i + 1} 行缺少章节标题")
            level = len(lines[i - 1].split()[0])
            body = [lines[i - 1]]
            for text in lines[i + 1 :]:
                if re.match(r"^#{1," + str(level) + r"} ", text):
                    break
                if not text.startswith("<!-- standards "):
                    body.append(text)
            result.append({"guide": guide, "text": "\n".join(body).strip()})
    return result
