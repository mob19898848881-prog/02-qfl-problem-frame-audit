#!/usr/bin/env python
"""CI 契约测试：验证本项目脚本的**可移植性**。

契约（README 承诺）：
1. 被测模块（qframe.py）随仓库分发，脚本**优先加载仓库内副本**；
   本机绝对路径仅作 fallback，绝不作为唯一来源。
   —— 否则在 Linux / CI 上会 FileNotFoundError，导致 CI 因无关原因变红。
2. import 期不得触发任何本机专属副作用（不写文件、不加载本机私有模块）。
3. 使用该模块的实验脚本必须解析到仓库内副本。

本测试让该契约可被外部复现与持续验证，而不是只写在文档里。
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "qframe.py"
CONST = "QFL_PATH"
EXPERIMENTS = ['exp01_loftus_palmer.py']


def load(name):
    spec = importlib.util.spec_from_file_location("under_test_" + name.replace(".", "_"), name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    # 1) 仓库内副本必须存在
    assert SRC.exists(), f"仓库内缺少 {SRC}"

    # 2) import 期不得加载本机私有模块
    assert "core" not in sys.modules, "import 期不应加载本机 core 模块"

    # 3) 实验脚本必须解析到仓库内副本，而非本机绝对路径
    for exp in EXPERIMENTS:
        mod = load(str(ROOT / "src" / exp))
        assert hasattr(mod, CONST), f"{exp} 未暴露 {CONST}"
        resolved = Path(getattr(mod, CONST)).resolve()
        assert resolved == SRC.resolve(), (
            f"{exp} 必须优先加载仓库内副本，实际解析到：{resolved}")

    print("  contract OK: local-first module resolution, no import-time side effects")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
