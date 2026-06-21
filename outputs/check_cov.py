import json
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
t = d.get('totals', {})
print('covered=', t.get('covered_lines'))
print('stmts=', t.get('num_statements'))
print('pct=', t.get('percent_covered'))
