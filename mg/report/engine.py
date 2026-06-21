"""
W27 D3: Report Engine - 多模板 + 数据驱动 + 多格式输出.
面向企业: 审核完自动出报告/PPT/PDF, 不依赖 LLM.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class OutputFormat(str, Enum):
    MD = "md"
    HTML = "html"
    JSON = "json"
    PDF = "pdf"
    PPTX = "pptx"
    TXT = "txt"


class SectionType(str, Enum):
    TITLE = "title"          # 标题页
    TEXT = "text"            # 纯文本
    TABLE = "table"          # 表格
    CHART = "chart"          # 图表 (SVG/PNG)
    LIST = "list"            # 列表
    METRIC = "metric"        # 指标卡
    IMAGE = "image"          # 图片
    PAGEBREAK = "pagebreak"  # 分页


@dataclass
class Section:
    type: SectionType
    title: str = ""
    data: Any = None
    options: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type.value,
            "title": self.title,
            "data": self.data,
            "options": self.options,
        }


@dataclass
class Report:
    """报告."""
    title: str = "Report"
    subtitle: str = ""
    author: str = ""
    sections: list[Section] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "subtitle": self.subtitle,
            "author": self.author,
            "sections": [s.to_dict() for s in self.sections],
            "metadata": self.metadata,
            "timestamp_ms": self.timestamp_ms,
        }


class ReportEngine:
    """报告引擎 - 多模板 + 多格式."""

    def __init__(self) -> None:
        self.templates: dict[str, Report] = {}
        self.format_handlers: dict[OutputFormat, Any] = {}

    def register_template(self, name: str, report: Report) -> None:
        self.templates[name] = report

    def load_template(self, name: str, data: dict[str, Any]) -> Report:
        """从模板和数据生成 Report (用 {{key}} 占位)."""
        if name not in self.templates:
            raise KeyError(f"template '{name}' not found")
        tpl = self.templates[name]
        # 简单模板替换: 递归 fill
        new = Report(
            title=self._fill(tpl.title, data),
            subtitle=self._fill(tpl.subtitle, data),
            author=self._fill(tpl.author, data),
            metadata=dict(tpl.metadata),
            timestamp_ms=int(time.time() * 1000),
        )
        for sec in tpl.sections:
            new.sections.append(Section(
                type=sec.type,
                title=self._fill(sec.title, data),
                data=self._fill_value(sec.data, data),
                options=dict(sec.options),
            ))
        return new

    def _fill(self, s: str, data: dict) -> str:
        if not isinstance(s, str):
            return s
        for k, v in data.items():
            s = s.replace("{{" + k + "}}", str(v))
        return s

    def _fill_value(self, v: Any, data: dict) -> Any:
        if isinstance(v, str):
            return self._fill(v, data)
        if isinstance(v, dict):
            return {k: self._fill_value(vv, data) for k, vv in v.items()}
        if isinstance(v, list):
            return [self._fill_value(i, data) for i in v]
        return v

    def render(self, report: Report, fmt: OutputFormat) -> str:
        """渲染为指定格式."""
        if fmt == OutputFormat.MD:
            return self._render_md(report)
        if fmt == OutputFormat.HTML:
            return self._render_html(report)
        if fmt == OutputFormat.JSON:
            return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
        if fmt == OutputFormat.TXT:
            return self._render_txt(report)
        if fmt == OutputFormat.PDF:
            return self._render_pdf_proxy(report)
        if fmt == OutputFormat.PPTX:
            return self._render_pptx_proxy(report)
        raise ValueError(f"unsupported format: {fmt}")

    def _render_md(self, r: Report) -> str:
        lines = [f"# {r.title}", ""]
        if r.subtitle:
            lines.append(f"## {r.subtitle}")
            lines.append("")
        if r.author:
            lines.append(f"**作者**: {r.author}  ")
        lines.append(f"**时间**: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r.timestamp_ms/1000)) if r.timestamp_ms else '-'}")
        lines.append("")
        for sec in r.sections:
            if sec.type == SectionType.PAGEBREAK:
                lines.append("\n---\n")
                continue
            if sec.title:
                lines.append(f"## {sec.title}")
                lines.append("")
            if sec.type == SectionType.TEXT:
                lines.append(str(sec.data))
            elif sec.type == SectionType.LIST:
                if isinstance(sec.data, list):
                    for item in sec.data:
                        lines.append(f"- {item}")
                else:
                    lines.append(str(sec.data))
            elif sec.type == SectionType.TABLE:
                lines.append(self._render_md_table(sec.data))
            elif sec.type == SectionType.METRIC:
                lines.append(self._render_md_metrics(sec.data))
            elif sec.type == SectionType.CHART:
                lines.append(f"![chart]({sec.data})")
            lines.append("")
        return "\n".join(lines)

    def _render_md_table(self, data: Any) -> str:
        if not isinstance(data, dict) or "headers" not in data:
            return str(data)
        headers = data["headers"]
        rows = data.get("rows", [])
        lines = ["| " + " | ".join(str(h) for h in headers) + " |"]
        lines.append("|" + "|".join(["---"] * len(headers)) + "|")
        for r in rows:
            lines.append("| " + " | ".join(str(c) for c in r) + " |")
        return "\n".join(lines)

    def _render_md_metrics(self, data: Any) -> str:
        if not isinstance(data, list):
            return str(data)
        lines = []
        for m in data:
            label = m.get("label", "?")
            value = m.get("value", "?")
            unit = m.get("unit", "")
            lines.append(f"- **{label}**: {value}{unit}")
        return "\n".join(lines)

    def _render_html(self, r: Report) -> str:
        body = self._render_md(r)
        # 简化: HTML 包裹
        return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{r.title}</title>
<style>
body {{ font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
       max-width: 900px; margin: 32px auto; padding: 0 24px; line-height: 1.6;
       color: #1e293b; }}
h1 {{ border-bottom: 2px solid #3b82f6; padding-bottom: 8px; }}
h2 {{ color: #1e40af; margin-top: 24px; }}
table {{ border-collapse: collapse; width: 100%; margin: 16px 0; }}
th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; }}
th {{ background: #f1f5f9; }}
code {{ background: #f1f5f9; padding: 2px 6px; border-radius: 4px; }}
</style></head><body>
{body}
</body></html>"""

    def _render_txt(self, r: Report) -> str:
        # 简化: 去 markdown 标记
        md = self._render_md(r)
        return md.replace("#", "").replace("|", " ").replace("---", "---")

    def _render_pdf_proxy(self, r: Report) -> str:
        """PDF proxy: 输出 HTML, 真 PDF 需 weasyprint/reportlab (按需)."""
        return ("[PDF 渲染需要 weasyprint/reportlab]\n\n"
                + self._render_html(r))

    def _render_pptx_proxy(self, r: Report) -> str:
        """PPTX proxy: 输出大纲, 真 PPTX 需 python-pptx (按需)."""
        lines = [f"PPT OUTLINE: {r.title}", ""]
        for i, sec in enumerate(r.sections, 1):
            lines.append(f"--- Slide {i}: {sec.title or sec.type.value} ---")
            if sec.type == SectionType.TEXT:
                lines.append(str(sec.data))
            elif sec.type == SectionType.LIST:
                for item in (sec.data or []):
                    lines.append(f"  - {item}")
            else:
                lines.append(f"  [{sec.type.value}] {str(sec.data)[:100]}")
        return "\n".join(lines)

    def save(self, report: Report, path: Path, fmt: OutputFormat | None = None) -> None:
        """保存报告."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if fmt is None:
            ext = path.suffix.lower().lstrip(".")
            fmt_map = {".md": OutputFormat.MD, ".html": OutputFormat.HTML,
                       ".json": OutputFormat.JSON, ".txt": OutputFormat.TXT,
                       ".pdf": OutputFormat.PDF, ".pptx": OutputFormat.PPTX}
            fmt = fmt_map.get("." + ext, OutputFormat.MD)
        content = self.render(report, fmt)
        if fmt == OutputFormat.JSON:
            path.write_text(content, encoding="utf-8")
        else:
            path.write_text(content, encoding="utf-8")
