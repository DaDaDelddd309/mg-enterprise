#!/usr/bin/env python3.12
"""MG __main__ - zipapp 入口"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
try:
    from mg.boot import main
    main()
except Exception as e:
    print(f"[MG zipapp] {type(e).__name__}: {e}", file=sys.stderr)
    sys.exit(1)
