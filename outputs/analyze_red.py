import sys
sys.path.insert(0, r'D:\MG_MGX')
from mg.aegis.cross_scan import scan_project
r = scan_project(r'D:\MG_MGX\mg', 'test')
print('red by rule:')
counts = {}
for f in r.red_findings:
    rid = f.get('rule_id', '?')
    counts[rid] = counts.get(rid, 0) + 1
for k, v in sorted(counts.items(), key=lambda x: -x[1]):
    print(f'  {k}: {v}')
print()
print('sample red:')
for f in r.red_findings[:5]:
    print(f'  {f.get("file")}:{f.get("line")} {f.get("rule_id")} {f.get("title")}')
