"""MG_MGX Phase 1 集成验证 - 12 个 Operator 全部加载并跑核心 smoke test."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

# 1. 全部导入
from mg.operators import (
    BaseOperator, OperatorContext, OperatorResult, OperatorRegistry, operator_method,
    ScreenOperator, FileOperator, MouseOperator, KeyboardOperator, WindowOperator,
    ProcessOperator, ShellOperator, BrowserOperator, VisionOperator, AudioOperator, LLMOperator,
)
from mg.operators import register_all

print("=" * 60)
print("MG_MGX Phase 1 集成验证 - 12 Operators")
print("=" * 60)

# 2. Registry 全量注册
mapping = register_all()
print(f"\n[Registry] {len(mapping)} operators registered:")
for name, cls in mapping.items():
    print(f"   {name:12s} -> {cls.__name__} v{cls.version}")

# 3. 每个 Operator 跑一次轻量 smoke
print("\n[Smoke Test]")
tests = [
    (ScreenOperator, lambda op: op.get_screen_size()),
    (FileOperator, lambda op: op.exists(r"D:\MG_MGX\README.md")),
    (MouseOperator, lambda op: op.size()),
    (KeyboardOperator, lambda op: op.press("enter")),  # 注: 会真的按键
    (WindowOperator, lambda op: op.list_windows()),
    (ProcessOperator, lambda op: op.list()),
    (ShellOperator, lambda op: op.run(["cmd", "/c", "echo", "ok"])),
    (BrowserOperator, lambda op: op.url({"type": "fake", "url": "https://example.com", "title": "x"})),
    (VisionOperator, lambda op: op.info(r"D:\MG_MGX\outputs\screenshots\test_1781681375815_0x0_100x100.png")),
    (AudioOperator, lambda op: op.get_voice_list()),
    (LLMOperator, lambda op: op.count_tokens("Hello world")),
]

import time
ok = 0
for op_cls, fn in tests:
    op = op_cls()
    try:
        r = fn(op)
        if r.success:
            print(f"   OK   {op.name:10s} {op.version}  -  {r.data if isinstance(r.data, dict) else r.data}")
            ok += 1
        else:
            print(f"   FAIL {op.name:10s} - {r.error}")
    except Exception as e:
        print(f"   ERR  {op.name:10s} - {type(e).__name__}: {str(e)[:60]}")

print(f"\n[Result] {ok}/{len(tests)} operators passed smoke test")
print("\n=== Phase 1 集成验证完成 ===")
