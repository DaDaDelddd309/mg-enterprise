import json
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
for p in ['mg\\llm_review.py', 'mg\\bandit.py', 'mg\\autofix.py', 'mg\\llm_patch.py', 'mg\\trivy.py']:
    info = d['files'].get(p, {})
    s = info.get('summary', {})
    print(f"{p}: {s.get('percent_covered', 0):.1f}% ({s.get('covered_lines', 0)}/{s.get('num_statements', 0)})")
