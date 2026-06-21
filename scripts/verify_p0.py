"""验证 P0-001 (基础结构) + P0-005 (类型系统) + P0-002 (配置) + P0-004 (错误)."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg import __version__, __status__
print(f"MG_MGX v{__version__} ({__status__})")
print()

# 类型系统
from mg.core import Task, Step, Intent, IntentCategory, StepState, StealthLevel, PersonaName
from mg.core import LogEntry, LogLevel

t = Task(query="查深圳天气", persona=PersonaName.WARM_SENIOR)
s = Step(name="查天气", workflow="weather_forecast", stealth_level=StealthLevel.BASIC)
t.add_step(s)
t.update_progress()
print(f"Task: id={t.id}, persona={t.persona.value}, progress={t.progress_pct}%")
print(f"Step: name={s.name}, workflow={s.workflow}, state={s.state.value}")
print(f"IntentCategory: {IntentCategory.QUERY.value}")

# 错误系统
from mg.core import MGError, ErrorCode, OperatorError, WorkflowError, DetectiveError
try:
    raise OperatorError("鼠标点击失败", code=ErrorCode.OPERATOR_TIMEOUT)
except MGError as e:
    print(f"Caught: {e}")
    d = e.to_dict()
    print(f"  code_name={d['code_name']}, recoverable={d['recoverable']}")

# 配置系统
from mg.config import get_settings
cfg = get_settings()
print(f"Config: env={cfg.environment}, LLM={cfg.llm.default_model}, "
      f"Detective stealth={cfg.detective.default_stealth_level}")
print(f"Safe dict (api_key redacted): llm.api_key={cfg.to_safe_dict()['llm']['api_key']}")

print()
print("=== P0-001 + P0-002 + P0-004 + P0-005 ALL OK ===")
