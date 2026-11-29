"""运行单元测试并生成 Codecov 需要的 junit.xml + coverage.xml。

用法：
    python -m tests.run_coverage -- -q --junitxml=junit.xml -o junit_family=legacy

`--` 之后的参数原样透传给 pytest；默认额外开启覆盖率统计。
"""

from __future__ import annotations

import subprocess
import sys


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--":
        args = args[1:]

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "--cov",
        "--cov-report=xml:coverage.xml",
        *args,
    ]
    print("Running:", " ".join(cmd), flush=True)
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
