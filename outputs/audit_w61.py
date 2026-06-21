import json
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
files = d.get('files', {})
cats = {}
for path, info in files.items():
    s = info.get('summary', {})
    stmt = s.get('num_statements', 0)
    cov = s.get('percent_covered', 0)
    covered = s.get('covered_lines', 0)
    if stmt < 5: continue
    p = path.replace('\\', '/')
    parts = p.split('/')
    if len(parts) >= 2 and parts[0] == 'mg':
        cat = parts[1] if len(parts) >= 3 else 'mg_root'
    else:
        cat = 'other'
    if cat not in cats: cats[cat] = [0, 0, 0]
    cats[cat][0] += stmt
    cats[cat][1] += covered
    cats[cat][2] += 1

print('=== W61 收官子包覆盖 ===')
for cat, (stmts, cov, cnt) in sorted(cats.items(), key=lambda x: -x[1][0]):
    if stmts == 0: continue
    pct = (cov / stmts * 100) if stmts else 0
    flag = ' [老基建]' if pct < 30 and stmts > 200 else ''
    print(f'  {cat:<30s} {pct:>5.1f}%   {cov:>5d}/{stmts:>5d}  ({cnt} files){flag}')
