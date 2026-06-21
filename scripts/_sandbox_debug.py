import json
import os
import sys
import time
import traceback
import builtins

ALLOWED_PATHS = os.environ.get("MG_ALLOWED_PATHS", "").split(":")
ALLOWED_PATHS = [p for p in ALLOWED_PATHS if p]
print("ALLOWED_PATHS:", ALLOWED_PATHS, file=sys.stderr)
print("MG_NETWORK:", os.environ.get("MG_NETWORK"), file=sys.stderr)

def check_path(p):
    if not ALLOWED_PATHS:
        return True
    p_abs = os.path.abspath(p)
    print(f"  check_path({p}) abs={p_abs}", file=sys.stderr)
    for ap in ALLOWED_PATHS:
        ap_abs = os.path.abspath(ap)
        print(f"    vs {ap_abs}: {p_abs.startswith(ap_abs)}", file=sys.stderr)
    return any(p_abs.startswith(os.path.abspath(ap)) for ap in ALLOWED_PATHS)

_orig_open = builtins.open
def safe_open(file, *args, **kwargs):
    if not check_path(str(file)):
        raise PermissionError(f"path not allowed: {file}")
    return _orig_open(file, *args, **kwargs)
builtins.open = safe_open

if os.environ.get("MG_NETWORK") == "0":
    import socket as _socket
    def _no_network(*a, **k):
        raise PermissionError("network access denied in sandbox")
    _socket.socket = _no_network
    print("Network blocked", file=sys.stderr)

# 跑 plugin
plugin_path = r"C:\Users\Administrator\AppData\Local\Temp\mg_demo_xxxx\net_plugin.py"
print("Loading:", plugin_path, file=sys.stderr)
print("File exists:", os.path.exists(plugin_path), file=sys.stderr)
print("File content:", file=sys.stderr)
try:
    with builtins.open(plugin_path, "r", encoding="utf-8") as f:
        print(f.read()[:500], file=sys.stderr)
except Exception as e:
    print("load err:", e, file=sys.stderr)

import importlib.util
spec = importlib.util.spec_from_file_location("test_plug", plugin_path)
mod = importlib.util.module_from_spec(spec)
sys.modules["test_plug"] = mod
mod.__builtins__ = builtins
try:
    spec.loader.exec_module(mod)
    print("exec_module ok", file=sys.stderr)
except PermissionError as e:
    print("PermissionError:", e, file=sys.stderr)
except Exception as e:
    print("Other err:", type(e).__name__, e, file=sys.stderr)
