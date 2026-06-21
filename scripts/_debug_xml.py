import ast
from mg.bandit import check_xml_parse
src = 'import xml.etree.ElementTree as ET\nET.parse("x.xml")\n'
tree = ast.parse(src)
findings = []
for n in ast.walk(tree):
    findings.extend(check_xml_parse(n, src))
for f in findings:
    print(f.test_id, f.name, f.line, f.message)
print("findings:", len(findings))
