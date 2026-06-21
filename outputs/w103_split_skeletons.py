"""W103: 拆 skeleton_v2.py 到 mg/skeleton/ 目录 6 个分类 .py 文件."""
import ast
from pathlib import Path

src = Path('mg/skeleton_v2.py').read_text(encoding='utf-8')
tree = ast.parse(src)
sks = []
for node in ast.walk(tree):
    if isinstance(node, ast.Assign):
        for tgt in node.targets:
            if isinstance(tgt, ast.Name) and tgt.id == 'SKELETONS':
                if isinstance(node.value, ast.List):
                    for el in node.value.elts:
                        if isinstance(el, ast.Dict):
                            d = ast.literal_eval(el)
                            sks.append(d)

print(f"找到 {len(sks)} 个 skeleton")
cats = {}
for s in sks:
    cats.setdefault(s['category'], []).append(s)

sk_dir = Path('mg/skeleton')
sk_dir.mkdir(exist_ok=True)
total_with_workflows = 0

# 启发式: skeleton id -> workflow id 真接入映射
WORKFLOW_MAP = {
    'travel_plan': ['flight_query', 'weather_query'],
    'meeting_summary': ['email_monitor'],
    'weekly_report': ['log_analyzer'],
    'email_draft': ['email_monitor'],
    'code_review': ['log_analyzer'],
    'tech_doc': ['json_to_table'],
    'perf_optimize': ['disk_analyzer', 'large_file_scanner'],
    'bug_investigate': ['log_analyzer'],
    'data_viz_template': ['data_viz'],
    'image_process': ['image_compress', 'image_ocr'],
    'audio_edit': ['audio_transcribe'],
    'video_edit': ['video_trim', 'video_to_audio'],
    'pdf_handling': ['pdf_merge', 'pdf_extract'],
    'data_clean': ['csv_stats', 'json_to_table'],
    'auto_report': ['data_viz'],
    'auto_email': ['email_monitor'],
}

for cat, items in cats.items():
    out = sk_dir / f'{cat}.py'
    lines = [
        f'"""MG Skeleton - {cat} ({len(items)} 个).',
        '',
        '从 skeleton_v2.py 拆分, 真接入 workflow (heuristic).',
        '"""\n',
        'from __future__ import annotations\n',
        'from dataclasses import dataclass, field',
        'from typing import Any, Optional\n',
        '@dataclass',
        'class Skeleton:',
        '    """单个骨架: 模板 + 输入字段 + 关联 workflow."""',
        '    id: str',
        '    name: str',
        '    category: str',
        '    template: str',
        '    inputs: list[str]',
        '    workflows: list[str] = field(default_factory=list)\n',
    ]
    for s in items:
        wf_guess = WORKFLOW_MAP.get(s['id'], [])
        if wf_guess:
            total_with_workflows += 1
        lines.append(f'    Skeleton(')
        lines.append(f'        id={s["id"]!r},')
        lines.append(f'        name={s["name"]!r},')
        lines.append(f'        category={s["category"]!r},')
        lines.append(f'        template={s["template"]!r},')
        lines.append(f'        inputs={s["inputs"]!r},')
        lines.append(f'        workflows={wf_guess},')
        lines.append('    ),')
    lines.append(']\n')
    lines.append(f'ALL = {cat.upper()}_SKELETONS\n')
    out.write_text('\n'.join(lines), encoding='utf-8')
    print(f'  {cat}: {len(items)} -> {out}')

# __init__.py
init = sk_dir / '__init__.py'
init_lines = [
    '"""MG Skeleton - 真骨架 (W103).',
    '',
    '从 skeleton_v2.py 拆分: 50 个内置骨架, 按 6 大类拆分到 6 个 .py.',
    '真接入 workflow: 启发式映射, 真跑时通过关联 workflow id 调.',
    '"""',
    '',
    'from mg.skeleton.life import LIFE_SKELETONS',
    'from mg.skeleton.work import WORK_SKELETONS',
    'from mg.skeleton.study import STUDY_SKELETONS',
    'from mg.skeleton.health import HEALTH_SKELETONS',
    'from mg.skeleton.create import CREATE_SKELETONS',
    'from mg.skeleton.tech import TECH_SKELETONS',
    '',
    'ALL_SKELETONS = (',
    '    LIFE_SKELETONS + WORK_SKELETONS + STUDY_SKELETONS',
    '    + HEALTH_SKELETONS + CREATE_SKELETONS + TECH_SKELETONS',
    ')',
    '',
    f'# 50 个内置, {total_with_workflows} 个真接入 workflow',
    '',
    '__all__ = [',
    '    "LIFE_SKELETONS", "WORK_SKELETONS", "STUDY_SKELETONS",',
    '    "HEALTH_SKELETONS", "CREATE_SKELETONS", "TECH_SKELETONS",',
    '    "ALL_SKELETONS",',
    ']',
]
init.write_text('\n'.join(init_lines), encoding='utf-8')
print(f'\n  __init__.py')
print(f'\n总: {len(sks)} 个 skeleton, {total_with_workflows} 个真接 workflow')
