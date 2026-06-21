from mg.trivy import parse_pyproject
import tempfile
import os
import sys

with tempfile.NamedTemporaryFile(suffix='.toml', delete=False, mode='w') as f:
    f.write('[project]\nname = "test"\ndependencies = [\n    "requests>=2.28.0",\n    "click>=8.0",\n    "pyyaml>=6.0",\n]\n')
    path = f.name

deps = parse_pyproject(path)
print('deps:', deps)
os.unlink(path)
