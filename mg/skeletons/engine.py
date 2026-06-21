"""SkeletonEngine - 执行骨架 pipeline.

流程:
    1. 校验 inputs
    2. 拓扑排序 pipeline (按 depends_on)
    3. 每步用 LLM 填充 prompt (mock / ollama / openai)
    4. 渲染最终模板
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Optional

from jinja2 import Environment, StrictUndefined, Undefined, meta

from mg.core.errors import ErrorCode, OperatorError
from mg.skeletons.base import (
    BaseSkeleton, SkeletonContext, SkeletonResult, SkeletonStatus, SkeletonStep,
)
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class SkeletonEngine:
    """骨架执行引擎.

    模式:
        - mock: 用模板默认内容 (测试用)
        - llm: 用 LLM 填充 (需 LLMOperator)
    """

    def __init__(self, llm_provider: str = "mock", model: str = "qwen2.5:7b") -> None:
        self.llm_provider = llm_provider
        self.model = model
        self.env = Environment(undefined=Undefined)

    def execute(
        self,
        skeleton: BaseSkeleton,
        inputs: dict[str, Any],
    ) -> SkeletonResult:
        """执行骨架."""
        start = time.perf_counter()
        started_at = datetime.now()
        # 1. 校验 inputs
        if skeleton.input_schema is not None:
            try:
                validated = skeleton.input_schema(**inputs)
                inputs = validated.model_dump()
            except Exception as e:
                return SkeletonResult(
                    skeleton_name=skeleton.name,
                    status=SkeletonStatus.FAILED,
                    inputs=inputs,
                    outputs={},
                    error=f"Input validation failed: {e}",
                    duration_ms=(time.perf_counter() - start) * 1000,
                    started_at=started_at,
                    ended_at=datetime.now(),
                )
        # 2. 拓扑排序
        ctx = SkeletonContext(skeleton_name=skeleton.name, inputs=inputs)
        sorted_steps = self._topo_sort(skeleton.pipeline)
        if isinstance(sorted_steps, str):
            return SkeletonResult(
                skeleton_name=skeleton.name,
                status=SkeletonStatus.FAILED,
                inputs=inputs,
                outputs={},
                error=sorted_steps,
                duration_ms=(time.perf_counter() - start) * 1000,
                started_at=started_at,
                ended_at=datetime.now(),
            )
        # 3. 执行每步
        failed = 0
        for step in sorted_steps:
            try:
                output = self._execute_step(step, ctx)
                ctx.outputs[step.output_key] = output
            except Exception as e:
                _log.warning(f"[{skeleton.name}] step {step.name!r} failed: {e}")
                ctx.outputs[step.output_key] = f"[Step failed: {e}]"
                failed += 1
        # 4. 渲染最终
        try:
            final = self._render(skeleton, ctx)
        except Exception as e:
            return SkeletonResult(
                skeleton_name=skeleton.name,
                status=SkeletonStatus.FAILED,
                inputs=inputs,
                outputs=ctx.outputs,
                error=f"Render failed: {e}",
                duration_ms=(time.perf_counter() - start) * 1000,
                started_at=started_at,
                ended_at=datetime.now(),
            )
        status = (
            SkeletonStatus.SUCCESS if failed == 0
            else SkeletonStatus.PARTIAL if failed < len(sorted_steps)
            else SkeletonStatus.FAILED
        )
        return SkeletonResult(
            skeleton_name=skeleton.name,
            status=status,
            inputs=inputs,
            outputs=ctx.outputs,
            final_content=final,
            duration_ms=(time.perf_counter() - start) * 1000,
            started_at=started_at,
            ended_at=datetime.now(),
        )

    def _topo_sort(self, pipeline: list[SkeletonStep]) -> list[SkeletonStep] | str:
        """拓扑排序."""
        names = {s.name for s in pipeline}
        remaining = {s.name: s for s in pipeline}
        order: list[SkeletonStep] = []
        for _ in range(len(pipeline) * 2):
            for name, step in list(remaining.items()):
                if all(dep in [s.name for s in order] for dep in step.depends_on):
                    order.append(step)
                    del remaining[name]
            if not remaining:
                break
        if remaining:
            return f"Circular or missing deps: {list(remaining.keys())}"
        return order

    def _execute_step(self, step: SkeletonStep, ctx: SkeletonContext) -> str:
        """执行单步 (LLM 填充)."""
        # 渲染 prompt 模板
        template = self.env.from_string(step.prompt)
        prompt = template.render(
            inputs=ctx.inputs,
            variables=ctx.variables,
            outputs=ctx.outputs,
        )
        if self.llm_provider == "mock":
            # Mock: 返回 prompt + 默认填充
            return f"[MOCK] {step.name}: 基于 {list(ctx.inputs.keys())} 填充的内容"
        # 真实 LLM 调用
        try:
            from mg.operators.llm import LLMOperator
            op = LLMOperator()
            r = op.ask(prompt, system="你是 MG 智能助手, 输出专业准确.", provider=self.llm_provider, model=self.model)
            if r.success:
                return r.data.get("content", "")
            return f"[LLM failed: {r.error}]"
        except Exception as e:
            return f"[LLM error: {e}]"

    def _render(self, skeleton: BaseSkeleton, ctx: SkeletonContext) -> str:
        """渲染最终模板."""
        if not skeleton.render_template_str:
            # 默认: 输出所有 step output
            lines = [f"# {skeleton.name}\n"]
            for k, v in ctx.outputs.items():
                lines.append(f"## {k}\n\n{v}\n")
            return "\n".join(lines)
        template = self.env.from_string(skeleton.render_template_str)
        return template.render(
            inputs=ctx.inputs,
            variables=ctx.variables,
            outputs=ctx.outputs,
        )


__all__ = ["SkeletonEngine"]
