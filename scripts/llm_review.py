"""LLM Code Review Bot 入口 (W12 D3).

集成到 CI 网关:
    - 拿 git diff
    - 调 LLM (或 mock)
    - 输出 markdown 报告
    - 退出码: 0 = pass, 1 = fail
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


def main() -> int:
    parser = argparse.ArgumentParser(description="MG LLM Code Review")
    parser.add_argument("--base", default="HEAD~1", help="git base ref")
    parser.add_argument("--target", default="HEAD", help="git target ref")
    parser.add_argument("--cwd", default=str(BASE), help="git 仓库根")
    parser.add_argument("--diff", help="diff 文本文件 (空时从 git 取)")
    parser.add_argument("--mock", action="store_true", help="强制用 mock 评审器")
    parser.add_argument("--model", default="auto", help="LLM 模型")
    parser.add_argument("--output", help="输出 JSON 报告路径")
    parser.add_argument("--markdown", help="输出 markdown 报告路径")
    parser.add_argument("--min-score", type=int, default=70, help="最低通过分")
    parser.add_argument("--max-critical", type=int, default=0, help="最多 critical")
    parser.add_argument("--max-high", type=int, default=3, help="最多 high")
    args = parser.parse_args()

    # 延迟 import (脚本路径)
    from mg.llm_review import review_diff, ReviewReporter

    diff_text = ""
    if args.diff:
        diff_text = Path(args.diff).read_text(encoding="utf-8", errors="ignore")

    report = review_diff(
        diff_text=diff_text,
        use_llm=not args.mock,
        base=args.base,
        target=args.target,
        cwd=args.cwd,
        model=args.model,
    )
    reporter = ReviewReporter()

    # 输出 JSON
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(reporter.to_dict(report), f, indent=2, ensure_ascii=False)
        print(f"JSON: {args.output}")

    # 输出 markdown
    md_text = reporter.to_markdown(report)
    if args.markdown:
        Path(args.markdown).parent.mkdir(parents=True, exist_ok=True)
        with open(args.markdown, "w", encoding="utf-8") as f:
            f.write(md_text)
        print(f"Markdown: {args.markdown}")
    else:
        print(md_text)

    # 退出码
    print()
    print(f"Summary: score={report.overall_score}/100, "
          f"critical={report.critical_count}, high={report.high_count}, "
          f"praise={report.praise_count}, model={report.model}")
    if report.overall_score < args.min_score:
        print(f"FAIL: score < {args.min_score}")
        return 1
    if report.critical_count > args.max_critical:
        print(f"FAIL: critical > {args.max_critical}")
        return 1
    if report.high_count > args.max_high:
        print(f"FAIL: high > {args.max_high}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
