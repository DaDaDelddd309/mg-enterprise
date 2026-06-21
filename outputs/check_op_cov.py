import json
d = json.load(open(r'D:\MG_MGX\outputs\qa_r3\coverage.json', encoding='utf-8'))
op_files = [(p, s.get('summary', {})) for p, s in d['files'].items() if 'operators' in p and 'operators_extra' not in p]
op_files.sort(key=lambda x: -x[1].get('num_statements', 0))
total_s = sum(s.get('num_statements', 0) for _, s in op_files)
total_c = sum(s.get('covered_lines', 0) for _, s in op_files)
print(f'operators 总: {total_c}/{total_s} = {total_c/total_s*100:.1f}%')
for p, s in op_files[:10]:
    print(f'  {s.get("percent_covered", 0):5.1f}% {s.get("covered_lines", 0):4d}/{s.get("num_statements", 0):4d}  {p}')
