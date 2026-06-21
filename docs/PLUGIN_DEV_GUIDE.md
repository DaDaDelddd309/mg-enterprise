# MG_MGX Plugin 开发指南

> 5 分钟学会写一个企业级插件.

## 一、Plugin 是什么

MG Plugin = 一段独立可加载的 Python 类, 通过 `@plugin` 装饰器声明元数据, 业务层通过 `PluginRegistry` 注册/调用.

## 二、3 步写一个插件

### 1. 选 PluginType

| 类型 | 用途 |
|------|------|
| `PluginType.AUDIT` | 审核规则集 |
| `PluginType.REPORT` | 报告/PPT 模板 |
| `PluginType.ADAPTER` | 外部能力封装 (OCR/人脸/天网) |
| `PluginType.JUDGE` | LLM 裁判 |
| `PluginType.OPERATOR` | 桌面/网络 操作 |
| `PluginType.WORKFLOW` | 工作流 |
| `PluginType.HOOK` | 事件订阅 |
| `PluginType.CUSTOM` | 自定义 |

### 2. 写类 + 装饰器

```python
from mg.plugin import plugin, PluginType

@plugin(
    name="my_plugin",         # 必填, 唯一
    plugin_type=PluginType.AUDIT,  # 必填
    version="1.0.0",          # 必填
    description="...",        # 选填
    author="me",              # 选填
    config_schema={},         # 选填, 配置 schema
)
class MyPlugin:
    def __init__(self, **config):
        # config 来自注册时传入
        ...
```

### 3. 注册 + 使用

```python
from mg.plugin import PluginRegistry

r = PluginRegistry()
r.register_from_file("/path/to/my_plugin.py", "my_plugin")
inst = r.load("my_plugin")  # 实例化
# 调业务方法
findings = inst.instance.my_method(...)
```

## 三、3 个实战模板

### 模板 1: AUDIT 插件

```python
from mg.plugin import plugin, PluginType
from mg.audit import AuditFinding, AuditLevel, AuditCategory

@plugin(name="audit_x", plugin_type=PluginType.AUDIT, version="1.0")
class AuditX:
    RULES = [
        {"rule_id": "X1", "level": AuditLevel.ERROR, "category": AuditCategory.QUALITY,
         "title": "X 检测", "pattern": r"..."},
    ]
    def audit(self, code: str, target: str = "") -> list:
        import re
        out = []
        for r in self.RULES:
            m = re.search(r["pattern"], code)
            if m:
                out.append(AuditFinding(
                    rule_id=r["rule_id"], level=r["level"], category=r["category"],
                    title=r["title"], target=target, source=self.MANIFEST.name,
                    evidence={"match": m.group(0)[:100]},
                ))
        return out
```

### 模板 2: REPORT 插件

```python
from mg.plugin import plugin, PluginType
from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat

@plugin(name="report_x", plugin_type=PluginType.REPORT, version="1.0")
class ReportX:
    def __init__(self):
        self.engine = ReportEngine()
        self.engine.register_template("default", Report(
            title="{{title}}",
            sections=[Section(type=SectionType.TEXT, data="{{content}}")],
        ))

    def generate(self, data: dict, fmt: str = "md") -> str:
        rpt = self.engine.load_template("default", data)
        return self.engine.render(rpt, OutputFormat(fmt))
```

### 模板 3: ADAPTER 插件 (外部 SDK 接入)

```python
from mg.plugin import plugin, PluginType
from mg.adapter import Adapter, AdapterCapability, AdapterRequest, AdapterResponse

@plugin(name="ocr_x", plugin_type=PluginType.ADAPTER, version="1.0")
class OCRAdapterX(Adapter):
    name = "ocr_x"
    capabilities = [AdapterCapability.OCR]

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def __init__(self, api_key: str = ""):
        self.api_key = api_key

    def handle(self, req: AdapterRequest) -> AdapterResponse:
        # 接入真实 SDK
        # import your_sdk
        # result = your_sdk.call(req.payload)
        return AdapterResponse(ok=True, data={"text": "..."})
```

## 四、生命周期管理

```python
# 注册
r.register(manifest, config={...})
# 列出某类
audits = r.list_by_type(PluginType.AUDIT)
# 加载
inst = r.load("name")
# 调
inst.instance.your_method(...)
# 卸载
r.unload("name")
# 热重载
inst = r.reload("name")
# 状态
print(r.stats())
# 保存/恢复
r.save(state_path)  # 持久化
PluginRegistry().load_state(state_path)  # 恢复
```

## 五、Hook 订阅

```python
@plugin(name="listener", plugin_type=PluginType.HOOK, version="1.0")
class Listener:
    def on_user_input(self, text: str):
        print(f"got input: {text}")

r.register_from_file(...)
r.load("listener")
r.hook("user_input", "listener")
# 触发
r.emit("user_input", "hello world")
```

## 六、企业部署最佳实践

1. **每个能力一个 plugin** - OCR/人脸/PPT/审核 拆开
2. **config 用 schema 校验** - 必填/类型/默认值 显式声明
3. **失败要降级** - Adapter is_configured + 自动 fallback
4. **持久化 registry state** - 重启后自动恢复
5. **版本号严格** - 升 API 改 major

## 七、测试模式

```python
def test_my_plugin():
    from mg.plugin import PluginRegistry
    from pathlib import Path

    r = PluginRegistry()
    p = Path("plugins/examples/my_plugin.py")
    r.register_from_file(p, "my_plugin")
    inst = r.load("my_plugin").instance
    # 实际跑
    result = inst.my_method(...)
    assert result == expected
```

## 八、3 个内置示例

看 `plugins/examples/`:
- `audit_security.py` - 3 规则审核 (B110/B608/eval)
- `report_audit.py` - 审核结果出报告
- `ocr_adapter.py` - OCR 接入 (Mock)

直接复制改, 5 分钟一个插件.
