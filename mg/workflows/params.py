"""Params - Jinja2 参数模板.

用途:
    - 工作流 inputs 可以用 Jinja2 模板引用上下文变量
    - 例如: {"city": "{{ variables.city | default('Beijing') }}"}
    - 支持 filter / if / for 等 Jinja2 全部能力

设计:
    - ParamSpec: 单参数定义 (name / type / required / default / description)
    - ParamSchema: 一组 ParamSpec (描述工作流输入)
    - Params: 模板渲染器 (输入 dict + context → 渲染后 dict)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from jinja2 import Environment, StrictUndefined, Undefined, meta


@dataclass
class ParamSpec:
    """单参数定义.

    Attributes:
        name: 参数名
        type: Python type (int / str / bool / list / dict)
        required: 是否必须
        default: 默认值
        description: 文档
        choices: 限定可选值
        pattern: 正则校验 (str)
    """
    name: str
    type: type = str
    required: bool = True
    default: Any = None
    description: str = ""
    choices: Optional[list[Any]] = None
    pattern: Optional[str] = None

    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        """校验值. 返回 (ok, error_msg)."""
        if value is None:
            if self.required and self.default is None:
                return False, f"Param {self.name!r} is required"
            return True, None
        # 类型检查 (宽松)
        if not isinstance(value, self.type):
            if not (self.type is float and isinstance(value, int)):
                return False, f"Param {self.name!r} expected {self.type.__name__}, got {type(value).__name__}"
        # choices
        if self.choices is not None and value not in self.choices:
            return False, f"Param {self.name!r} must be one of {self.choices}, got {value!r}"
        # pattern
        if self.pattern and isinstance(value, str):
            if not re.match(self.pattern, value):
                return False, f"Param {self.name!r} does not match pattern {self.pattern!r}"
        return True, None


@dataclass
class ParamSchema:
    """参数 schema (一组 ParamSpec)."""
    params: list[ParamSpec] = field(default_factory=list)

    def add(self, spec: ParamSpec) -> "ParamSchema":
        self.params.append(spec)
        return self

    def get(self, name: str) -> Optional[ParamSpec]:
        for p in self.params:
            if p.name == name:
                return p
        return None

    def validate(self, values: dict[str, Any]) -> tuple[bool, list[str]]:
        """校验一组值."""
        errors: list[str] = []
        for p in self.params:
            v = values.get(p.name, p.default)
            ok, err = p.validate(v)
            if not ok and err:
                errors.append(err)
        return (len(errors) == 0, errors)

    def to_dict(self) -> list[dict[str, Any]]:
        return [
            {
                "name": p.name,
                "type": p.type.__name__,
                "required": p.required,
                "default": p.default,
                "description": p.description,
                "choices": p.choices,
                "pattern": p.pattern,
            }
            for p in self.params
        ]


class Params:
    """Jinja2 参数模板渲染器.

    用法:
        params = Params({"city": "{{ variables.city | default('Beijing') }}", "unit": "celsius"})
        rendered = params.render({"variables": {"city": "Shanghai"}})
        # → {"city": "Shanghai", "unit": "celsius"}
    """

    def __init__(self, template: dict[str, Any], undefined_strict: bool = False) -> None:
        self.template = template
        self.env = Environment(
            undefined=StrictUndefined if undefined_strict else Undefined,
            autoescape=False,  # 我们渲染的是值, 不是 HTML
        )
        # 预编译
        self._compiled = {
            k: self.env.from_string(str(v)) if self._has_jinja(v) else None
            for k, v in template.items()
        }

    def _has_jinja(self, value: Any) -> bool:
        if not isinstance(value, str):
            return False
        return "{{" in value or "{%" in value

    def render(self, context: dict[str, Any]) -> dict[str, Any]:
        """渲染模板 → dict."""
        out: dict[str, Any] = {}
        for k, v in self.template.items():
            compiled = self._compiled.get(k)
            if compiled is not None:
                try:
                    out[k] = compiled.render(**context)
                except Exception as e:
                    # 严格模式才抛错
                    if isinstance(self.env.undefined, type) and issubclass(self.env.undefined, StrictUndefined):
                        raise
                    # 默认未定义 → 保持原值
                    out[k] = v
            else:
                out[k] = v
        return out

    def required_vars(self) -> set[str]:
        """提取模板引用的所有变量名."""
        vars_: set[str] = set()
        for v in self.template.values():
            if not self._has_jinja(v):
                continue
            try:
                ast = self.env.parse(str(v))
                vars_.update(meta.find_undeclared_variables(ast))
            except Exception:
                get_logger(__name__).debug("swallowed", exc_info=True)
        return vars_


__all__ = ["Params", "ParamSpec", "ParamSchema"]
