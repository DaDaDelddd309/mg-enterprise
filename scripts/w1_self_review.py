"""MG_MGX W1 阶段自我审查报告 (阶段 1 D2 4 必做之一)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, r"D:\MG_MGX")

from mg.aegis import AegisCore


def main() -> None:
    aegis = AegisCore()
    # 审查 W1 D1-D2 写的所有新文件
    files = [
        r"D:\MG_MGX\mg\core\llm_provider.py",
        r"D:\MG_MGX\mg\llm_providers\litellm_provider.py",
        r"D:\MG_MGX\mg\llm_providers\registry.py",
        r"D:\MG_MGX\mg\llm_providers\__init__.py",
        r"D:\MG_MGX\mg\aegis\redblue.py",
        r"D:\MG_MGX\mg\aegis\__init__.py",
    ]
    print("=" * 70)
    print("MG AEGIS W1 自我审查报告 (阶段 1.5 红蓝审查)")
    print("=" * 70)
    result = aegis.review_files(files)
    print(f"\n[审查目标] {result['target']}")
    print(f"[审查时间] {result['timestamp']}")
    print(f"\n{'=' * 70}")
    print(f"[综合评分] {result['score']}/100")
    print(f"[评级]     {result['grade']}")
    print(f"{'=' * 70}")
    print(f"\n[Red 攻击队] 发现 {result['red_count']} 项 (eval/exec/prompt injection 危险模式)")
    for f in result["red"]:
        print(f"  - [{f['severity'].upper():8s}] {f['title']}")
        print(f"    {f['desc']}")
        print(f"    位置: {f['loc']}")
        print(f"    建议: {f['rec']}")
    print(f"\n[Blue 防御队] 发现 {result['blue_count']} 项 (缺失防御机制)")
    for f in result["blue"]:
        print(f"  - [{f['severity'].upper():8s}] {f['title']}")
        print(f"    {f['desc']}")
        print(f"    建议: {f['rec']}")
    print(f"\n[Purple 紫队] 综合协同: {result['grade']}")

    # 保存报告
    out_path = Path(r"D:\MG_MGX\outputs\qa_r3\w1_self_review.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n[报告保存] {out_path}")


if __name__ == "__main__":
    main()
