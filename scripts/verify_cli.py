"""P8 CLI 整合 - 端到端测试.

测试所有子命令的输入输出.
"""

import subprocess
import sys
import os
from pathlib import Path

# 设置环境
os.environ["PYTHONPATH"] = r"D:\MG_MGX"
os.environ["PYTHONIOENCODING"] = "utf-8"
PY = r"C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe"
CLI = r"D:\MG_MGX\mg\cli.py"


def run(args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    """运行 CLI 子命令, 返回 (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            [PY, CLI] + args,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "TIMEOUT"


def test(name: str, args: list[str], expect_success: bool = True) -> bool:
    rc, out, err = run(args, timeout=30)
    ok = (rc == 0) == expect_success
    status = "[OK]" if ok else "[FAIL]"
    out_len = len(out) if out else 0
    print(f"  {status} {name:30s} rc={rc} out_len={out_len}")
    if not ok and err:
        err_first = err.split("\n")[0][:100]
        print(f"        err: {err_first}")
    return ok


# 1. help
print("=" * 60)
print("1. CLI self-test")
print("=" * 60)
test("mg --help", ["--help"])
test("mg --version", ["--version"])


# 2. system commands
print("\n" + "=" * 60)
print("2. system commands")
print("=" * 60)
test("mg status", ["status"])
test("mg doctor", ["doctor"])


# 3. lists
print("\n" + "=" * 60)
print("3. lists")
print("=" * 60)
test("mg ops list", ["ops", "list"])
test("mg workflows list", ["workflows", "list"])
test("mg skeletons list", ["skeletons", "list"])
test("mg personas list", ["personas", "list"])
test("mg tasks list", ["tasks", "list"])
test("mg tasks stats", ["tasks", "stats"])


# 4. ask (自然语言)
print("\n" + "=" * 60)
print("4. ask (自然语言)")
print("=" * 60)
test("ask weather", ["ask", "北京天气"])
test("ask 600519", ["ask", "600519 股票"])
test("ask github", ["ask", "github anthropics/anthropic-sdk-python"])
test("ask bilibili", ["ask", "B站视频"])
test("ask unknown", ["ask", "不存在的意图 xyz"], expect_success=False)


# 5. skeleton run
print("\n" + "=" * 60)
print("5. skeleton run")
print("=" * 60)
test("skeleton travel", ["skeletons", "run", "travel_plan_3days",
                          "--inputs", '{"destination": "西安", "days": 3, "budget": "中等", "preferences": "历史"}'])
test("skeleton okr", ["skeletons", "run", "okr",
                       "--inputs", '{"quarter": "2026Q3", "team": "MG", "company_objectives": "本地优先"}'])


# 6. workflow run
print("\n" + "=" * 60)
print("6. workflow run")
print("=" * 60)
test("workflow backup", ["workflows", "run", "backup",
                          "--inputs", '{"source": "D:/MG_MGX/scripts", "dest": "D:/MG_MGX/outputs/test_cli", "format": "zip", "keep": 1}'])


# 7. weather 直接
print("\n" + "=" * 60)
print("7. mg weather")
print("=" * 60)
test("weather direct", ["weather", "上海"])


# 8. 错误处理
print("\n" + "=" * 60)
print("8. error handling")
print("=" * 60)
test("unknown workflow", ["workflows", "run", "nonexistent_xyz"], expect_success=False)
test("unknown skeleton", ["skeletons", "run", "nonexistent_xyz"], expect_success=False)


print("\n" + "=" * 60)
print("P8 CLI 端到端测试完成")
print("=" * 60)
