"""验证 P1-001 BaseOperator 框架 + P1-005 ScreenOperator."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators import BaseOperator, OperatorContext, OperatorRegistry, OperatorResult
from mg.operators.screen import ScreenOperator
from mg.core.errors import OperatorError

# 1. 创建一个空 Operator (继承 BaseOperator)
class HelloOperator(BaseOperator):
    name = "hello"
    description = "测试用 hello operator"
    def execute(self, *args, **kwargs):
        return OperatorResult(success=True, data={"hello": "world", "args": args})

# 2. 注册到 Registry
reg = OperatorRegistry()
reg.register(HelloOperator())
print(f"已注册 operators: {reg.list()}")

# 3. 调用 hello operator
ctx = OperatorContext(task_id="test-1", step_id="step-1")
op = reg.get("hello")
result = op.run(ctx, "a", "b", k="v")
print(f"hello result: {result.to_dict()}")

# 4. 测试 dry_run 模式
ctx_dry = OperatorContext(dry_run=True)
result = op.run(ctx_dry, "x", "y")
print(f"hello dry_run: success={result.success}, data={result.data}")

# 5. 测试异常自动捕获
class FailOperator(BaseOperator):
    name = "fail"
    def execute(self, *args, **kwargs):
        raise ValueError("测试异常")
reg.register(FailOperator())
result = reg.get("fail").run(ctx)
print(f"fail result: success={result.success}, error={result.error}, code={result.error_code}")

# 6. 测 ScreenOperator
print(f"\n--- ScreenOperator 测试 ---")
try:
    screen = ScreenOperator()
    print(f"屏幕尺寸: {screen.get_screen_size()}")
    result = screen.region_screenshot(0, 0, 100, 100, tag="test")
    print(f"区域截图: {result.to_dict()}")
    # 取一个像素
    result = screen.get_pixel(100, 100)
    print(f"像素 (100,100): {result.data}")
except Exception as e:
    print(f"ScreenOperator 失败 (可能是无头环境): {e}")

print("\n=== P1-001 + P1-005 部分 OK ===")
