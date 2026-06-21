"""LLM Code Review 测试 (W12 D6)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(r"D:\MG_MGX")
sys.path.insert(0, str(BASE))

from mg.llm_review import (
    DIMENSION_LABELS,
    DiffParser,
    FileDiff,
    FileReview,
    LLMReviewer,
    MockReviewer,
    ReviewDimension,
    ReviewFinding,
    ReviewReport,
    ReviewReporter,
    ReviewSeverity,
    review_diff,
)


# ============== Diff Parser ==============

SAMPLE_DIFF = """diff --git a/mg/foo.py b/mg/foo.py
new file mode 100644
index 0000000..abc1234
--- /dev/null
+++ b/mg/foo.py
@@ -0,0 +1,5 @@
+def hello():
+    print("hi")
+    return 42
+
+class Bar:
+    pass
diff --git a/mg/bad.py b/mg/bad.py
--- a/mg/bad.py
+++ b/mg/bad.py
@@ -1,3 +1,5 @@
 def unsafe():
-    return 1
+    user_input = input("cmd: ")
+    eval(user_input)
+    subprocess.call(user_input, shell=True)
diff --git a/mg/silent.py b/mg/silent.py
--- a/mg/silent.py
+++ b/mg/silent.py
@@ -1,2 +1,4 @@
 def silent():
+    try:
+        risky()
+    except Exception: pass
"""


def test_diff_parser_basic() -> bool:
    """基本 diff 解析."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    assert len(files) == 3
    assert files[0].path == "mg/foo.py"
    assert files[0].is_new is True
    assert files[1].path == "mg/bad.py"
    assert files[2].path == "mg/silent.py"
    print(f"  [PASS] test_diff_parser_basic (3 files)")
    return True


def test_diff_parser_hunks() -> bool:
    """解析 hunk."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    assert files[0].hunks[0].new_start == 1
    # foo.py new file, 6 added lines (5 code + 1 empty)
    assert files[0].added_count == 6
    # bad.py: -1 +3
    assert files[1].removed_count == 1
    assert files[1].added_count == 3
    # silent.py: +3
    assert files[2].added_count == 3
    print(f"  [PASS] test_diff_parser_hunks (hunks ok)")
    return True


def test_diff_parser_added_lines() -> bool:
    """added_lines (行号 + 内容)."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    added = files[1].hunks[0].added_lines()
    # bad.py 新增 3 行
    assert len(added) == 3
    line_no, content = added[0]
    assert line_no == 2  # new_start=2
    assert "user_input" in content
    print(f"  [PASS] test_diff_parser_added_lines ({len(added)} lines)")
    return True


def test_diff_parser_changed_code() -> bool:
    """提取 changed code."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    code = files[1].hunks[0].changed_code()
    assert "user_input" in code
    assert "eval(user_input)" in code
    assert "shell=True" in code
    print(f"  [PASS] test_diff_parser_changed_code")
    return True


def test_diff_parser_empty() -> bool:
    """空 diff."""
    parser = DiffParser()
    files = parser.parse("")
    assert files == []
    print("  [PASS] test_diff_parser_empty")
    return True


# ============== Mock Reviewer ==============

def test_mock_reviewer_eval() -> bool:
    """Mock 评审 - eval/exec 检测."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    review = reviewer.review_file(files[1])  # bad.py
    titles = [f.title for f in review.findings]
    assert any("eval" in t.lower() for t in titles)
    print(f"  [PASS] test_mock_reviewer_eval (eval detected)")
    return True


def test_mock_reviewer_shell_true() -> bool:
    """Mock 评审 - shell=True 检测."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    review = reviewer.review_file(files[1])
    titles = [f.title for f in review.findings]
    assert any("shell=True" in t for t in titles)
    print(f"  [PASS] test_mock_reviewer_shell_true")
    return True


def test_mock_reviewer_swallow() -> bool:
    """Mock 评审 - except pass 检测."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    review = reviewer.review_file(files[2])  # silent.py
    titles = [f.title for f in review.findings]
    assert any("吞" in t for t in titles)
    print(f"  [PASS] test_mock_reviewer_swallow")
    return True


def test_mock_reviewer_clean_praise() -> bool:
    """Mock 评审 - 干净代码给 praise."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    review = reviewer.review_file(files[0])  # foo.py - clean
    praises = [f for f in review.findings if f.severity == ReviewSeverity.PRAISE]
    assert len(praises) >= 1
    print(f"  [PASS] test_mock_reviewer_clean_praise ({len(praises)} praises)")
    return True


def test_mock_reviewer_score() -> bool:
    """Mock 评分."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    review = reviewer.review_file(files[1])  # bad
    assert review.score < 100
    assert review.score > 0
    print(f"  [PASS] test_mock_reviewer_score (bad.py={review.score})")
    return True


# ============== Reviewer Batch ==============

def test_reviewer_batch() -> bool:
    """批量评审."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    reviews = reviewer.review_batch(files)
    assert len(reviews) == 3
    scores = [r.score for r in reviews]
    print(f"  [PASS] test_reviewer_batch (scores={scores})")
    return True


# ============== LLM Reviewer ==============

def test_llm_reviewer_fallback() -> bool:
    """LLM 评审 (无 provider 时降级 mock)."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = LLMReviewer(model_name="nonexistent")
    review = reviewer.review_file(files[1])
    # 没真 provider 也会降级到 mock, 有 finding
    assert review.score < 100
    print(f"  [PASS] test_llm_reviewer_fallback (fallback to mock, score={review.score})")
    return True


# ============== Report ==============

def test_report_overall() -> bool:
    """整体评分."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    file_reviews = reviewer.review_batch(files)
    scores = [f.score for f in file_reviews]
    overall = int(sum(scores) / len(scores))
    report = ReviewReport(
        files=file_reviews,
        overall_score=overall,
        dimensions={},
        duration_ms=100,
        summary="test",
    )
    assert report.overall_score > 0
    assert report.critical_count >= 0
    assert report.high_count >= 0
    print(f"  [PASS] test_report_overall (overall={overall}, crit={report.critical_count})")
    return True


def test_report_critical_high_count() -> bool:
    """critical/high 计数."""
    fr = FileReview(
        file="x.py",
        diff=FileDiff(path="x.py"),
        findings=[
            ReviewFinding(ReviewDimension.SECURITY, ReviewSeverity.CRITICAL, "c1"),
            ReviewFinding(ReviewDimension.SECURITY, ReviewSeverity.CRITICAL, "c2"),
            ReviewFinding(ReviewDimension.QUALITY, ReviewSeverity.HIGH, "h1"),
        ],
    )
    report = ReviewReport(files=[fr], overall_score=60)
    assert report.critical_count == 2
    assert report.high_count == 1
    print(f"  [PASS] test_report_critical_high_count")
    return True


# ============== Reporter ==============

def test_reporter_markdown() -> bool:
    """生成 markdown 报告."""
    parser = DiffParser()
    files = parser.parse(SAMPLE_DIFF)
    reviewer = MockReviewer()
    file_reviews = reviewer.review_batch(files)
    report = ReviewReport(
        files=file_reviews,
        overall_score=75,
        dimensions={"security": 60, "quality": 90},
        duration_ms=1234,
        summary="test summary",
        model="mock",
    )
    reporter = ReviewReporter()
    md = reporter.to_markdown(report)
    assert "##" in md  # heading
    assert "75/100" in md
    assert "test summary" in md
    assert "mg/bad.py" in md
    assert "Dimensions" in md
    print(f"  [PASS] test_reporter_markdown ({len(md)} chars)")
    return True


def test_reporter_to_dict() -> bool:
    """to_dict 序列化."""
    fr = FileReview(
        file="a.py",
        diff=FileDiff(path="a.py"),
        findings=[
            ReviewFinding(ReviewDimension.SECURITY, ReviewSeverity.HIGH, "test", file="a.py", line=10),
        ],
    )
    report = ReviewReport(files=[fr], overall_score=80, dimensions={"security": 70}, summary="s", model="mock")
    reporter = ReviewReporter()
    d = reporter.to_dict(report)
    assert d["overall_score"] == 80
    assert d["model"] == "mock"
    assert d["files"][0]["file"] == "a.py"
    assert d["files"][0]["findings"][0]["line"] == 10
    print(f"  [PASS] test_reporter_to_dict")
    return True


# ============== review_diff 顶层 API ==============

def test_review_diff_mock() -> bool:
    """review_diff 用 mock."""
    report = review_diff(diff_text=SAMPLE_DIFF, use_llm=False)
    assert report.overall_score > 0
    assert len(report.files) == 3
    assert report.model == "mock"
    print(f"  [PASS] test_review_diff_mock (score={report.overall_score})")
    return True


def test_review_diff_empty() -> bool:
    """空 diff."""
    report = review_diff(diff_text="", use_llm=False)
    assert report.overall_score == 100
    assert "无" in report.summary or "无" in str(report.summary)
    print(f"  [PASS] test_review_diff_empty (100)")
    return True


def test_review_diff_dimensions() -> bool:
    """维度得分."""
    report = review_diff(diff_text=SAMPLE_DIFF, use_llm=False)
    # bad.py + silent.py -> security + error_handling 扣分
    assert "security" in report.dimensions
    assert "error_handling" in report.dimensions
    print(f"  [PASS] test_review_diff_dimensions ({list(report.dimensions.keys())})")
    return True


# ============== Finding ==============

def test_finding_to_dict() -> bool:
    """Finding 序列化."""
    f = ReviewFinding(
        dimension=ReviewDimension.SECURITY,
        severity=ReviewSeverity.HIGH,
        title="test title",
        description="desc",
        file="x.py",
        line=42,
        suggestion="fix it",
    )
    d = f.to_dict()
    assert d["title"] == "test title"
    assert d["severity"] == "high"
    assert d["dimension"] == "security"
    assert d["line"] == 42
    print("  [PASS] test_finding_to_dict")
    return True


# ============== Dimension labels ==============

def test_dimension_labels() -> bool:
    """6 维度中文标签."""
    assert len(DIMENSION_LABELS) == 6
    assert DIMENSION_LABELS[ReviewDimension.SECURITY] == "安全性"
    assert DIMENSION_LABELS[ReviewDimension.QUALITY] == "代码质量"
    print(f"  [PASS] test_dimension_labels (6 dims)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("LLM Code Review 测试 (W12 D6)")
    print("=" * 60)
    tests = [
        test_diff_parser_basic,
        test_diff_parser_hunks,
        test_diff_parser_changed_code,
        test_diff_parser_added_lines,
        test_diff_parser_empty,
        test_mock_reviewer_eval,
        test_mock_reviewer_shell_true,
        test_mock_reviewer_swallow,
        test_mock_reviewer_clean_praise,
        test_mock_reviewer_score,
        test_reviewer_batch,
        test_llm_reviewer_fallback,
        test_report_overall,
        test_report_critical_high_count,
        test_reporter_markdown,
        test_reporter_to_dict,
        test_review_diff_mock,
        test_review_diff_empty,
        test_review_diff_dimensions,
        test_finding_to_dict,
        test_dimension_labels,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All LLM Review tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
