"""W27 D3 Report Engine 测试."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def test_output_format_enum() -> bool:
    """OutputFormat 6 态."""
    from mg.report import OutputFormat
    assert OutputFormat.MD.value == "md"
    assert OutputFormat.HTML.value == "html"
    assert OutputFormat.JSON.value == "json"
    assert OutputFormat.PDF.value == "pdf"
    assert OutputFormat.PPTX.value == "pptx"
    assert OutputFormat.TXT.value == "txt"
    print("  [PASS] test_output_format_enum")
    return True


def test_section_type_enum() -> bool:
    """SectionType 8 态."""
    from mg.report import SectionType
    assert SectionType.TITLE.value == "title"
    assert SectionType.TEXT.value == "text"
    assert SectionType.TABLE.value == "table"
    assert SectionType.CHART.value == "chart"
    assert SectionType.LIST.value == "list"
    assert SectionType.METRIC.value == "metric"
    assert SectionType.IMAGE.value == "image"
    assert SectionType.PAGEBREAK.value == "pagebreak"
    print("  [PASS] test_section_type_enum")
    return True


def test_section_to_dict() -> bool:
    """Section.to_dict."""
    from mg.report import Section, SectionType
    s = Section(type=SectionType.TEXT, title="t", data="x", options={"k": 1})
    d = s.to_dict()
    assert d["type"] == "text"
    assert d["title"] == "t"
    print("  [PASS] test_section_to_dict")
    return True


def test_report_to_dict() -> bool:
    """Report.to_dict."""
    from mg.report import Report, Section, SectionType
    r = Report(title="T", sections=[Section(type=SectionType.TEXT, data="x")])
    d = r.to_dict()
    assert d["title"] == "T"
    assert len(d["sections"]) == 1
    print("  [PASS] test_report_to_dict")
    return True


def test_engine_register_template() -> bool:
    """register template."""
    from mg.report import ReportEngine, Report
    e = ReportEngine()
    e.register_template("t", Report(title="T"))
    assert "t" in e.templates
    print("  [PASS] test_engine_register_template")
    return True


def test_engine_load_template() -> bool:
    """load + 模板替换."""
    from mg.report import ReportEngine, Report, Section, SectionType
    e = ReportEngine()
    r = Report(
        title="Report for {{name}}",
        subtitle="{{date}}",
        sections=[
            Section(type=SectionType.TEXT, data="Hello {{name}}"),
            Section(type=SectionType.LIST, data=["{{a}}", "{{b}}"]),
        ],
    )
    e.register_template("greet", r)
    out = e.load_template("greet", {"name": "MG", "date": "2026", "a": "x", "b": "y"})
    assert out.title == "Report for MG"
    assert "Hello MG" in str(out.sections[0].data)
    print("  [PASS] test_engine_load_template")
    return True


def test_engine_load_template_not_found() -> bool:
    """load 不存在模板报错."""
    from mg.report import ReportEngine
    e = ReportEngine()
    try:
        e.load_template("nope", {})
        assert False, "should raise"
    except KeyError:
        pass
    print("  [PASS] test_engine_load_template_not_found")
    return True


def test_render_md() -> bool:
    """render MD."""
    from mg.report import ReportEngine, Report, Section, SectionType
    e = ReportEngine()
    r = Report(title="T", sections=[
        Section(type=SectionType.TEXT, data="hello"),
        Section(type=SectionType.LIST, data=["a", "b"]),
    ])
    out = e.render(r, ReportEngine()._render_md.__globals__["OutputFormat"].MD)
    assert "# T" in out
    assert "hello" in out
    assert "- a" in out
    print("  [PASS] test_render_md")
    return True


def test_render_md_table() -> bool:
    """render MD table."""
    from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat
    e = ReportEngine()
    r = Report(sections=[Section(type=SectionType.TABLE, data={
        "headers": ["A", "B"], "rows": [[1, 2], [3, 4]]
    })])
    out = e.render(r, OutputFormat.MD)
    assert "| A | B |" in out
    assert "| 1 | 2 |" in out
    print("  [PASS] test_render_md_table")
    return True


def test_render_md_metrics() -> bool:
    """render MD metrics."""
    from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat
    e = ReportEngine()
    r = Report(sections=[Section(type=SectionType.METRIC, data=[
        {"label": "Score", "value": 95, "unit": "/100"},
        {"label": "Tests", "value": 871},
    ])])
    out = e.render(r, OutputFormat.MD)
    assert "**Score**: 95/100" in out
    assert "**Tests**: 871" in out
    print("  [PASS] test_render_md_metrics")
    return True


def test_render_html() -> bool:
    """render HTML."""
    from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat
    e = ReportEngine()
    r = Report(title="T", sections=[Section(type=SectionType.TEXT, data="hi")])
    out = e.render(r, OutputFormat.HTML)
    assert "<!DOCTYPE html>" in out
    assert "T" in out
    print("  [PASS] test_render_html")
    return True


def test_render_json() -> bool:
    """render JSON."""
    from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat
    e = ReportEngine()
    r = Report(title="T")
    out = e.render(r, OutputFormat.JSON)
    import json
    data = json.loads(out)
    assert data["title"] == "T"
    print("  [PASS] test_render_json")
    return True


def test_render_txt() -> bool:
    """render TXT."""
    from mg.report import ReportEngine, Report, OutputFormat
    e = ReportEngine()
    r = Report(title="T")
    out = e.render(r, OutputFormat.TXT)
    assert "T" in out
    print("  [PASS] test_render_txt")
    return True


def test_render_pdf_proxy() -> bool:
    """PDF proxy 输出 HTML."""
    from mg.report import ReportEngine, Report, OutputFormat
    e = ReportEngine()
    r = Report(title="T")
    out = e.render(r, OutputFormat.PDF)
    assert "PDF" in out or "<!DOCTYPE" in out
    print("  [PASS] test_render_pdf_proxy")
    return True


def test_render_pptx_proxy() -> bool:
    """PPTX proxy 输出大纲."""
    from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat
    e = ReportEngine()
    r = Report(title="T", sections=[
        Section(type=SectionType.TEXT, title="S1", data="slide1"),
        Section(type=SectionType.LIST, title="S2", data=["a", "b"]),
    ])
    out = e.render(r, OutputFormat.PPTX)
    assert "Slide 1" in out
    assert "Slide 2" in out
    print("  [PASS] test_render_pptx_proxy")
    return True


def test_render_pagebreak() -> bool:
    """PAGEBREAK 渲染分隔符."""
    from mg.report import ReportEngine, Report, Section, SectionType, OutputFormat
    e = ReportEngine()
    r = Report(sections=[
        Section(type=SectionType.TEXT, data="A"),
        Section(type=SectionType.PAGEBREAK),
        Section(type=SectionType.TEXT, data="B"),
    ])
    out = e.render(r, OutputFormat.MD)
    assert "---" in out
    print("  [PASS] test_render_pagebreak")
    return True


def test_save() -> bool:
    """save 文件."""
    from mg.report import ReportEngine, Report, Section, SectionType
    e = ReportEngine()
    r = Report(title="T", sections=[Section(type=SectionType.TEXT, data="x")])
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "r.md"
        e.save(r, p)
        assert p.exists()
        content = p.read_text(encoding="utf-8")
        assert "T" in content
    print("  [PASS] test_save")
    return True


def test_save_format_from_ext() -> bool:
    """save 按扩展名选格式."""
    from mg.report import ReportEngine, Report, Section, SectionType
    e = ReportEngine()
    r = Report(title="T", sections=[Section(type=SectionType.TEXT, data="x")])
    with tempfile.TemporaryDirectory() as tmp:
        for ext, expect in [("html", "<!DOCTYPE"), ("md", "#"), ("txt", "T")]:
            p = Path(tmp) / f"r.{ext}"
            e.save(r, p)
            content = p.read_text(encoding="utf-8")
            assert expect in content, f"{ext}: missing {expect}"
    print("  [PASS] test_save_format_from_ext")
    return True


def test_save_pdf_extension() -> bool:
    """save .pdf 输出 HTML proxy."""
    from mg.report import ReportEngine, Report
    e = ReportEngine()
    r = Report(title="T")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "r.pdf"
        e.save(r, p)
        content = p.read_text(encoding="utf-8")
        # proxy 走 html
        assert "<!DOCTYPE" in content or "PDF" in content
    print("  [PASS] test_save_pdf_extension")
    return True


def test_template_recursive_fill() -> bool:
    """递归模板替换."""
    from mg.report import ReportEngine, Report, Section, SectionType
    e = ReportEngine()
    r = Report(
        title="T",
        sections=[Section(
            type=SectionType.TABLE,
            data={"headers": ["{{h1}}", "{{h2}}"], "rows": [["{{a}}", "{{b}}"]]},
        )],
    )
    e.register_template("t", r)
    out = e.load_template("t", {"h1": "Name", "h2": "Value", "a": "x", "b": "y"})
    data = out.sections[0].data
    assert data["headers"] == ["Name", "Value"]
    assert data["rows"] == [["x", "y"]]
    print("  [PASS] test_template_recursive_fill")
    return True


def main() -> int:
    print("=" * 60)
    print("MG W27 D3 Report Engine Tests")
    print("=" * 60)
    tests = [
        test_output_format_enum,
        test_section_type_enum,
        test_section_to_dict,
        test_report_to_dict,
        test_engine_register_template,
        test_engine_load_template,
        test_engine_load_template_not_found,
        test_render_md,
        test_render_md_table,
        test_render_md_metrics,
        test_render_html,
        test_render_json,
        test_render_txt,
        test_render_pdf_proxy,
        test_render_pptx_proxy,
        test_render_pagebreak,
        test_save,
        test_save_format_from_ext,
        test_save_pdf_extension,
        test_template_recursive_fill,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
            else:
                failed += 1
                print(f"  [FAIL] {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  [ERROR] {t.__name__}: {e}")
    print()
    if failed == 0:
        print(f"Total: {passed} tests")
        print("[OK] All Report Engine tests passed")
        return 0
    else:
        print(f"FAILED: {failed} / {passed + failed}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
