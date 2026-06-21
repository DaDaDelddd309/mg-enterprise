"""看哪些 workflow 文件有真实业务代码 (超过 50 行内 lambda)."""
import json
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
files = d.get('files', {})
# 列出 workflow 文件按 stmt 排序
wf = []
for p, info in files.items():
    if 'workflows' in p and '__init__' not in p:
        s = info.get('summary', {})
        wf.append((p, s.get('num_statements', 0), s.get('percent_covered', 0), s.get('covered_lines', 0)))
wf.sort(key=lambda x: -x[1])
print('=== top 15 大的 workflow 文件 ===')
for p, s, c, l in wf[:15]:
    print(f'  {s:4d} stmts  {c:5.1f}%  {l:3d}  {p}')
