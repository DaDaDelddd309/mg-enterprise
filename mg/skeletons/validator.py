"""SkeletonValidator - JSON Schema 验证."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


class SkeletonValidator:
    """骨架验证器.

    功能:
        - 验证 input dict 符合 input_schema (Pydantic)
        - 验证骨架文件格式 (JSON 模板)
    """

    def validate_inputs(
        self,
        schema: type,  # Pydantic BaseModel subclass
        inputs: dict[str, Any],
    ) -> tuple[bool, list[str]]:
        if schema is None:
            return True, []
        try:
            schema(**inputs)
            return True, []
        except Exception as e:
            return False, [str(e)]

    def validate_template_file(self, path: str) -> dict[str, Any]:
        """验证骨架 JSON 文件."""
        import json
        from pathlib import Path
        p = Path(path)
        if not p.exists():
            raise OperatorError(
                f"Skeleton file not found: {p}",
                code=ErrorCode.OPERATOR_UNSAFE_ACTION,
            )
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise OperatorError(
                f"Invalid JSON: {e}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )
        # 必填字段
        required = ["name", "pipeline", "render_template"]
        missing = [r for r in required if r not in data]
        if missing:
            raise OperatorError(
                f"Missing fields: {missing}",
                code=ErrorCode.WORKFLOW_INVALID_INPUT,
            )
        return data


__all__ = ["SkeletonValidator"]
