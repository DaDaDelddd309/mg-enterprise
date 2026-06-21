"""Coverage 分析: 列出 100% / 0% 文件 + 优先级建议."""
import json
from pathlib import Path
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
files = d.get('files', {})
rows = []
for path, info in files.items():
    s = info.get('summary', {})
    cov = s.get('percent_covered', 0)
    miss = s.get('missing_lines', 0)
    stmt = s.get('num_statements', 0)
    if stmt < 5:  # 跳过小文件
        continue
    rows.append((path, stmt, miss, cov))
rows.sort(key=lambda x: -x[3])  # 覆盖率降序
print("=" * 80)
print("MG Coverage Analysis")
print("=" * 80)
print(f"Total files (>=5 stmts): {len(rows)}")
print()
print("Top 20 高覆盖 (>=70%):")
for p, s, m, c in [r for r in rows if r[3] >= 70][:20]:
    print(f"  {c:5.1f}%  {s:4d} stmts  {p}")
print()
print("Bottom 20 低覆盖 (<10%):")
for p, s, m, c in sorted([r for r in rows if r[3] < 10], key=lambda x: -x[1])[:20]:
    print(f"  {c:5.1f}%  {s:4d} stmts  {p}")
print()
# 类别汇总
categories = {}
for p, s, m, c in rows:
    parts = p.replace('\\', '/').split('/')
    if len(parts) >= 2:
        cat = parts[1] if parts[0] == 'mg' else parts[0]
    else:
        cat = 'root'
    if cat not in categories:
        categories[cat] = [0, 0, 0.0, 0]  # stmts, covered, weighted_pct, count
    categories[cat][0] += s
    categories[cat][1] += int(s * c / 100)
    categories[cat][3] += 1
print("按子包汇总:")
for cat, (stmts, cov, _, count) in sorted(categories.items(), key=lambda x: -x[1][0]):
    pct = (cov / stmts * 100) if stmts else 0
    print(f"  mg/{cat:30s}  {pct:5.1f}%  {cov:5d}/{stmts:5d}  ({count} files)")
