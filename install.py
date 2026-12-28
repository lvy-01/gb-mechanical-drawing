#!/usr/bin/env python3
"""Install only listed package files. Never merge into an existing skill."""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
NAME = "gb-mechanical-drawing"
SOURCE = Path(__file__).resolve().parent / "skills" / NAME
sys.path.insert(0, str(SOURCE / "scripts"))
from gbdraw import configure_console
from gbdraw.resources import describe, environment, inventory, regular_file


def install(root, portable, check_only):
    entries, _ = inventory(SOURCE, portable)
    target = root.expanduser().resolve() / NAME
    if target.is_symlink() or (target.exists() and (target.resolve() != target or not target.is_dir())):
        raise ValueError(f"目标为链接或非目录，保留原状 {target}")
    if target.exists():
        changed = []
        for name in entries:
            path = target / name
            if not regular_file(target, name) or path.read_bytes() != (SOURCE / name).read_bytes():
                changed.append(name)
        if portable and (target / "assets").exists():
            changed.append("assets/")
        if changed:
            raise ValueError(f"目标 {target} 已存在且有差异，保留现场。差异文件 {', '.join(changed)}")
        print(f"所选文件已安装且一致 {target}")
        return
    if check_only:
        print(f"待安装位置 {target}（未写入）")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".gb-drawing-", dir=target.parent) as tmp:
        stage = Path(tmp) / NAME
        for name in entries:
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SOURCE / name, stage / name)
        inventory(stage, portable)
        if target.exists() or target.is_symlink():
            raise ValueError(f"目标已被创建，保留现场 {target}")
        stage.rename(target)
    print(f"已安装 {target}，在新会话调用 $gb-mechanical-drawing")


def main():
    configure_console()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    parser = argparse.ArgumentParser(description="安装当前仓库的国标制图技能")
    parser.add_argument("--skills-root", type=Path, default=home / "skills", help="指定 skills 父目录")
    parser.add_argument("--portable", action="store_true", help="省略个人 DWG 和 PNG")
    parser.add_argument("--check-only", action="store_true", help="检查资源、工具与安装冲突，不写入目标")
    args = parser.parse_args()
    try:
        describe(environment(args.portable))
        install(args.skills_root, args.portable, args.check_only)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"安装检查失败 · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
