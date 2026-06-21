import sys
sys.path.insert(0, r'D:\MG_MGX')
from mg.aegis.cross_scan import scan_project
r = scan_project(r'D:\MG_MGX\mg', 'test')
print('red by file:')
counts = {}
for f in r.red_findings:
    fname = str(f.get('file', '?'))
    if '\\' in fname: fname = fname.split('\\')[-1]
    if '/' in fname: fname = fname.split('/')[-1]
    counts[fname] = counts.get(fname, 0) + 1
for k, v in sorted(counts.items(), key=lambda x: -x[1])[:15]:
    print(f'  {k}: {v}')
print()
print('eval/exec remaining:')
for f in [x for x in r.red_findings if x.get('rule_id') == 'AE-007']:
    print(f"  {f.get('file')}:{f.get('line')} {f.get('snippet')}")
