from mg.aegis.cross_scan import scan_project
from pathlib import Path
r = scan_project(Path(r"D:\MG_MGX\apps"), "apps")
print(f"apps/: {r.files_scanned} files, {r.lines_scanned} LOC, {len(r.red_findings)} red, {len(r.blue_findings)} blue, {r.duration_ms}ms")
for f in r.red_findings[:5]:
    print(f"  RED: {f['file']}:{f['line']} {f['title']}")
