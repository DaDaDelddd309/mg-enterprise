import sys
sys.path.insert(0, r'D:\MG_MGX')
from scripts.ci_gate import run_cross_scan
r = run_cross_scan()
print(f'stage: {r.stage}')
print(f'passed: {r.passed}')
print(f'score: {r.score}/100')
print(f'duration: {r.duration_ms}ms')
print(f'red: {r.details.get("red_findings")}, blue: {r.details.get("blue_findings")}')
print(f'files: {r.details.get("files_scanned")}, lines: {r.details.get("lines_scanned")}')
