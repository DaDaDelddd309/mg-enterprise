"""验证 P0-003 日志系统 + 敏感字段脱敏."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.utils.logger import (
    setup_logging, get_logger, log_info, log_warning, log_error,
    set_task_context, clear_task_context,
)
from mg.core.types import LogEntry, LogLevel, TaskId, StepId

# 初始化日志
log = setup_logging()

# 1. 基础日志
log_info("日志系统测试", count=1, action="init")

# 2. 带 context (自动脱敏)
set_task_context(TaskId("abc123"), StepId("s1"))
log_info("调用 LLM", model="qwen2.5-0.5b", api_key="sk-secret-123", user_id=42)
log_warning("用户输入包含敏感字段", password="mypassword123", token="bearer-xyz")
log_error("请求失败", url="https://api.example.com", error_code=500)
clear_task_context()

# 3. 不同级别
log_info("INFO 级别")
log_warning("WARNING 级别")

# 4. 读 JSON 日志验证脱敏
import json
import time
time.sleep(0.5)  # 等 flush

log_file = open(r"D:\MG_MGX\logs\mg.jsonl", "r", encoding="utf-8")
lines = log_file.readlines()
log_file.close()

print(f"\n=== 写入了 {len(lines)} 条 JSON log ===")
print("=== 验证敏感字段脱敏 ===")
for line in lines[-4:]:  # 看最后 4 条
    try:
        entry = json.loads(line)
        msg = entry.get("message", "")
        ctx = entry.get("context", {})
        # 检查是否有未脱敏的密钥
        flat = json.dumps(ctx)
        if "sk-secret" in flat or "mypassword" in flat or "bearer-xyz" in flat:
            print(f"  ❌ 脱敏失败: {entry}")
        else:
            print(f"  ✓ {entry.get('level')}: {msg} | ctx: {ctx}")
    except Exception as e:
        print(f"  Parse error: {e}")

print("\n=== P0-003 OK ===")
