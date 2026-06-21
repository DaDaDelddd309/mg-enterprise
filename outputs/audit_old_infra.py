"""老基建覆盖率全景."""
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
    if cat not in cats: cats[cat] = [0, 0, 0, []]
    cats[cat][0] += stmt
    cats[cat][1] += covered
    cats[cat][2] += 1
    if cov < 30:
        cats[cat][3].append((path, cov, stmt, covered))

print('=== 老基建 (W30-W60 没动的) 覆盖率全景 ===')
hdr = '{:<30s} {:<8s} {:<15s} {:<8s} 低覆盖文件数'
print(hdr.format('子包', '覆盖', '已盖/总数', '文件数'))
print('-' * 80)
total_stmts = total_cov = 0
for cat, (stmts, cov, cnt, low_files) in sorted(cats.items(), key=lambda x: -x[1][0]):
    if stmts == 0: continue
    pct = (cov / stmts * 100) if stmts else 0
    low_count = len(low_files)
    total_stmts += stmts
    total_cov += cov
    flag = ' [老基建]' if pct < 30 and stmts > 200 else ''
    print('{:<30s} {:>5.1f}%   {:>5d}/{:>5d}  {:>4d}    {:>3d}{}'.format(
        cat, pct, cov, stmts, cnt, low_count, flag))
print('-' * 80)
print('{:<30s} {:>5.1f}%   {:>5d}/{:>5d}'.format(
    '总计', total_cov/total_stmts*100, total_cov, total_stmts))
