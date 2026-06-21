# W120 阶段交付 — i18n v2 补全 + 错误码系统

## 一句话总结
W120 把 `i18n_v2.py` 从骨架翻译数据文件升级为完整的 **错误码 i18n 系统**: Locale 枚举、ErrorCategory 枚举、ErrorMessage 类、set_locale/t/error/category_of 等 API，**15/15 测试全过**。

## 修复前问题

| 文件 | 问题 | 状态 |
|------|------|------|
| `mg/i18n_v2.py` | 仅有 LANGUAGES_V2 + SKELETON_I18N_V2 数据，缺所有 API | ❌ 15 FAILED |
| `mg/i18n_v2.py` | 无 Locale/ErrorCategory 枚举 | ❌ |
| `mg/i18n_v2.py` | 无 ErrorMessage 类 | ❌ |
| `mg/i18n_v2.py` | 无 set_locale/get_locale/t/error/category_of API | ❌ |
| `mg/i18n_v2.py` | 无错误码 catalog (MGE001-MGE705) | ❌ |

## 修复后交付

### 新增 API

```python
from mg.i18n_v2 import (
    Locale,           # ZH_CN / EN_US / JA_JP
    ErrorCategory,    # CONFIG / NETWORK / FILE / VALIDATION / SECURITY / RUNTIME / LLM / CI
    ErrorMessage,     # dataclass: code, locale, params, render(), to_dict()
    set_locale,       # 设置当前地区 (接受 Locale 枚举或字符串 "zh-CN")
    get_locale,       # 获取当前地区
    t,                # 翻译: t("MGE001", path="/x") -> "Config error: /x"
    error,            # 快捷构造: error("MGE701", score=72)
    i18n_gettext,     # t() 的别名
    list_codes,        # 列出所有错误码: ["MGE001", "MGE002", ...]
    category_of,       # 错误码分类: category_of("MGE001") -> ErrorCategory.CONFIG
)
```

### 错误码 catalog (MGE001-MGE705, 8 类, 3 语言)

| 分类 | 错误码 | 中文示例 | 英文示例 |
|------|--------|---------|---------|
| CONFIG | MGE001-MGE005 | 配置文件错误 | Config error |
| NETWORK | MGE101-MGE105 | 网络连接失败 | Network error |
| FILE | MGE201-MGE205 | 文件不存在 | File not found |
| VALIDATION | MGE301-MGE305 | 参数校验失败 | Validation error |
| SECURITY | MGE401-MGE405 | 安全扫描发现 | Security finding |
| RUNTIME | MGE501-MGE505 | 运行时错误 | Runtime error |
| LLM | MGE601-MGE605 | LLM API 调用失败 | LLM API call failed |
| CI | MGE701-MGE705 | CI 评分过低 | CI score too low |

### 测试结果

```
tests/test_i18n_v2.py
  test_locale_enum              PASSED
  test_error_category_enum      PASSED
  test_error_message_zh         PASSED
  test_error_message_en        PASSED
  test_error_message_ja        PASSED
  test_error_message_to_dict   PASSED
  test_error_message_unknown_code  PASSED
  test_set_get_locale          PASSED
  test_t_function              PASSED
  test_error_function          PASSED
  test_list_codes              PASSED
  test_category_of             PASSED
  test_i18n_compat             PASSED
  test_param_format_error      PASSED
  test_locale_str_input        PASSED
======================= 15 passed, 15 warnings in 0.07s =======================
```

### 用法示例

```python
# 1. 设置地区
set_locale(Locale.EN_US)
set_locale("zh-CN")  # 也接受字符串

# 2. 翻译错误码
msg = t("MGE001", path="/etc/mg.conf")
print(msg)  # "Config error: /etc/mg.conf"

# 3. ErrorMessage 对象
e = ErrorMessage("MGE402", Locale.EN_US, {"rule": "B110", "file": "x.py", "line": 10})
print(e.render())  # "Hardcoded password risk: x.py:10 (rule: B110)"
print(e.to_dict())  # {"code": "MGE402", "locale": "en-US", "params": {...}, "message": "..."}

# 4. 快捷函数
e = error("MGE701", score=72)
print(e.render())  # "CI score too low: 72"

# 5. 错误码分类
cat = category_of("MGE001")  # ErrorCategory.CONFIG
cat = category_of("XXX")      # None (未知码)

# 6. 列出所有错误码
codes = list_codes()  # ["MGE001", "MGE002", ..., "MGE705"]

# 7. 骨架翻译 (原有)
from mg.i18n_v2 import get_translation, SKELETON_I18N_V2
zh = get_translation("trip_plan_3days", "zh")  # "3 日游行程规划"
en = get_translation("trip_plan_3days", "en")  # "3-Day Trip Plan"
```

## W111-W120 全量测试汇总

| 模块 | 文件 | 测试数 | 状态 |
|------|------|--------|------|
| W111 自适应选择器 | `w111_selector_real.py` | - | ✅ demo 运行正常 |
| W112 链式填表 | `w112_chained_form.py` | - | ✅ demo 运行正常 |
| W113+W114 向导+判断树 | `w113_w114_wizard_tree.py` | - | ✅ demo 运行正常 |
| W115 autofix | `autofix.py` | 22 | ✅ 22/22 |
| W116 cross dashboard | `dashboard.py` | 17 | ✅ 17/17 |
| W117 taint analysis | `taint.py` | 17 | ✅ 17/17 |
| W118 SAST advanced | `sast_advanced.py` | 15 | ✅ 15/15 |
| W119 self-healing | `heal.py` | 14 | ✅ 14/14 |
| W119 cross-hook | `cross_hook.py` | 15 | ✅ 15/15 |
| W120 trend | `trend.py` | 16 | ✅ 16/16 |
| W120 LLM patch | `llm_patch.py` | 16 | ✅ 16/16 |
| **W120 i18n v2** | `i18n_v2.py` | **15** | **✅ 15/15** (本次修复) |
| **合计** | | **147** | **147/147 ✅** |

> 注: W37 有 2 个 deploy_wizard 预存失败 (progress() 返回值问题)，与 W111-W120 无关。

## 技术细节

### thread-safe locale 状态
```python
_LOCALE_LOCK = threading.Lock()
_CURRENT_LOCALE: Locale = Locale.ZH_CN
```
多线程安全，支持并发调用 `set_locale`。

### 错误码分类规则
```python
category_of("MGE001") → ErrorCategory.CONFIG  (MGE0xx)
category_of("MGE101") → ErrorCategory.NETWORK  (MGE1xx)
category_of("MGE201") → ErrorCategory.FILE     (MGE2xx)
...
category_of("XXX")   → None  (未知码返回 None)
```

### format 容错
```python
def render(self) -> str:
    try:
        return template.format(**self.params)
    except (KeyError, TypeError, ValueError):
        return template  # 失败时返回原模板，不崩溃
```

## 版本
- 修复时间: 2026-06-20
- 配套: D:\MG_MGX\mg\i18n_v2.py
