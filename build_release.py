#!/usr/bin/env python3
"""生成 AstrBot 21点插件的 Release 安装包（zip）。

用法：
    python build_release.py --output astrbot_plugin_blackjack.zip

打包内容固定为插件运行所需文件：源码、元数据、说明文档与 logo。
测试目录、CI 配置、开发文档等不进入安装包。
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# 必须存在，缺一个就拒绝打包，避免发出残缺包。
REQUIRED_FILES = [
    Path("metadata.yaml"),
    Path("requirements.txt"),
    Path("README.md"),
    Path("LICENSE"),
    Path("main.py"),
    Path("game_logic.py"),
    Path("game_session.py"),
    Path("models.py"),
    Path("__init__.py"),
    Path("logo.png"),
]

OPTIONAL_FILES = [
    Path("CHANGELOG.md"),
    Path("CONTRIBUTING.md"),
    Path("SECURITY.md"),
]

# 顶层目录名必须与 metadata.yaml 的 name 一致，AstrBot 载入插件时会用到。
NAME_RE = re.compile(r"^name:\s*([A-Za-z0-9._-]+)\s*$", re.MULTILINE)
REQUIRED_FILES_NAMES = {p.name for p in REQUIRED_FILES}


def read_plugin_name() -> str:
    metadata = (ROOT / "metadata.yaml").read_text(encoding="utf-8")
    match = NAME_RE.search(metadata)
    if not match:
        raise ValueError("metadata.yaml 中未找到合法的 name 字段")
    return match.group(1)


def validate_output(output: Path) -> None:
    if output.suffix.lower() != ".zip":
        raise ValueError("--output 必须以 .zip 结尾")
    if not output.parent.is_dir():
        raise ValueError(f"输出目录不存在：{output.parent}")
    if output.name in REQUIRED_FILES_NAMES:
        raise ValueError(f"输出文件名与源码文件冲突：{output.name}")


def build(output: Path) -> Path:
    for rel in REQUIRED_FILES:
        path = ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(f"缺少必需文件：{rel}")

    plugin_name = read_plugin_name()
    top = Path(plugin_name)

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in REQUIRED_FILES + OPTIONAL_FILES:
            path = ROOT / rel
            if path.is_file():
                zf.write(path, top / rel)

    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 AstrBot 21点插件 Release 包")
    parser.add_argument("--output", required=True, help="输出 zip 路径")
    args = parser.parse_args()

    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output

    try:
        validate_output(output)
        result = build(output)
    except Exception as exc:
        print(f"构建失败：{exc}", file=sys.stderr)
        return 1

    print(f"构建完成：{result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
