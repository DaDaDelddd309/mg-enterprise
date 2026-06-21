import json
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
files = d.get('files', {})
for p in ['mg\\workflows\\cache.py', 'mg\\workflows\\params.py', 'mg\\workflows\\registry.py', 'mg\\workflows\\base.py']:
    s = files.get(p, {}).get('summary', {})
    print(f"{p}: {s.get('percent_covered', 0):.1f}% ({s.get('covered_lines', 0)}/{s.get('num_statements', 0)})")
