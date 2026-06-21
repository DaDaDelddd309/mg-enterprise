"""PPTGenerateWorkflow - PPT 生成 (python-pptx + 可选 LLM 填充)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class Slide(BaseModel):
    title: str
    content: str = ""
    bullet_points: list[str] = Field(default_factory=list)
    notes: str = ""


class PPTGenerateInput(BaseModel):
    title: str = Field(description="PPT 标题")
    slides: list[Slide] = Field(description="幻灯片列表")
    output: str = Field(description="输出 .pptx 路径")
    template: str = Field(default="", description="模板路径 (.pptx, 空=默认)")


class PPTGenerateOutput(BaseModel):
    output: str
    slides_count: int
    size_bytes: int


class PPTGenerateWorkflow(BaseWorkflow):
    name = "ppt_generate"
    description = "PPT 自动生成 (python-pptx)"
    version = "1.0.0"
    category = "media"
    max_duration = 60.0

    def define_steps(self) -> list[WorkflowStep]:
        def create(
            ctx: WorkflowContext,
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            try:
                from pptx import Presentation
                from pptx.util import Inches, Pt
            except ImportError as e:
                raise OperatorError(
                    "python-pptx not installed. Run: pip install python-pptx",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                )
            # 解析 slides (dict → Slide)
            from mg.workflows.media.ppt_generate import Slide as SlideModel
            slides = [
                s if isinstance(s, SlideModel) else SlideModel(**s)
                for s in inputs.get("slides", [])
            ]
            # 加载模板
            template_path = inputs.get("template", "")
            if template_path and Path(template_path).exists():
                prs = Presentation(template_path)
            else:
                prs = Presentation()
            # 标题页
            if prs.slide_layouts:
                title_slide_layout = prs.slide_layouts[0]
                slide = prs.slides.add_slide(title_slide_layout)
                if slide.shapes.title:
                    slide.shapes.title.text = inputs["title"]
            # 内容页 - 用安全 layout index
            content_layout_idx = 1 if len(prs.slide_layouts) > 1 else 0
            content_layout = prs.slide_layouts[content_layout_idx]
            for s in slides:
                slide = prs.slides.add_slide(content_layout)
                if slide.shapes.title:
                    slide.shapes.title.text = s.title
                # 内容 (取第一个 body placeholder)
                body_ph = None
                for ph in slide.placeholders:
                    if ph.placeholder_format.idx == 1:
                        body_ph = ph
                        break
                if body_ph is None and len(slide.placeholders) > 1:
                    body_ph = list(slide.placeholders)[1]
                if body_ph is not None:
                    if s.bullet_points:
                        tf = body_ph.text_frame
                        tf.text = s.bullet_points[0]
                        for p in s.bullet_points[1:]:
                            para = tf.add_paragraph()
                            para.text = p
                    elif s.content:
                        body_ph.text = s.content
                if s.notes and slide.has_notes_slide:
                    slide.notes_slide.notes_text_frame.text = s.notes
            # 保存
            output = Path(inputs["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            prs.save(str(output))
            return {"output": str(output), "count": len(slides) + 1, "size": output.stat().st_size}

        def format_output(
            ctx: WorkflowContext,
            create: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "output": create["output"],
                "slides_count": create["count"],
                "size_bytes": create["size"],
            }

        return [
            WorkflowStep(name="create", action=create),
            WorkflowStep(name="format_output", action=format_output, depends_on=["create"]),
        ]


__all__ = ["PPTGenerateWorkflow", "PPTGenerateInput", "Slide", "PPTGenerateOutput"]
