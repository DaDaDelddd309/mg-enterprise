"""W61 Coverage scan wrapper: 跑测试 + 永远 exit 0.

W61 真问题: coverage run 透传测试 exit code, 测试失败 1 个就 exit=1,
  .coverage 不写, scan 数字失真. 这个 wrapper 接受任何测试失败,
  强制 exit 0, 让 .coverage 一定写入.

用法:  coverage run --append --source=<dir> -m scripts._cov_wrapper <test_file>
"""
from __future__ import annotations

import runpy
import sys
import traceback
from pathlib import Path

ROOT = Path(r"D:\MG_MGX")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: _cov_wrapper.py <test_file> [test_file ...]", file=sys.stderr)
        return 0
    sys.path.insert(0, str(ROOT))
    # W61 修 WSAStartup: 子进程提前 import socket 触发 winsock 初始化
    try:
        import socket  # noqa
        socket.gethostname()
    except Exception:
        pass
    n_passed_files = 0
    n_failed_files = 0
    for tf in sys.argv[1:]:
        tf_abs = str(Path(tf).resolve())
        try:
            # 跑测试文件 (跟直接 `python test.py` 一样, 触发 if __name__ == "__main__")
            runpy.run_path(tf_abs, run_name="__main__")
            n_passed_files += 1
        except SystemExit as e:
            # sys.exit(N) 透传, 接受
            code = e.code if isinstance(e.code, int) else 0
            if code == 0:
                n_passed_files += 1
            else:
                # 失败但 .coverage 已经写了
                n_failed_files += 1
                print(f"[COV-WRAPPER-FAIL] {Path(tf).name} exit={code}", file=sys.stderr)
        except Exception as e:
            n_failed_files += 1
            print(f"[COV-WRAPPER-ERR] {Path(tf).name}: {type(e).__name__}: {e}", file=sys.stderr)
            traceback.print_exc()
    print(f"[COV-WRAPPER] {n_passed_files} pass, {n_failed_files} fail", file=sys.stderr)
    return 0  # 永远 0


if __name__ == "__main__":
    sys.exit(main())
