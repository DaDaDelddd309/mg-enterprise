"""W109 single GGUF header parse test."""
import sys
sys.path.insert(0, 'D:/MG_MGX')
from mg.w109_gguf_registry import read_gguf_header, LM_STUDIO

for d in sorted(LM_STUDIO.iterdir()):
    if not d.is_dir():
        continue
    for gguf in sorted(d.glob('*.gguf')):
        info = read_gguf_header(gguf)
        arch = info.get('general.architecture', '?')
        name = info.get('general.name', '?')
        size_mb = info.get('size_mb', 0)
        n_t = info.get('n_tensors', 0)
        print(f"{gguf.name[:50]:50s} {size_mb:7.1f}MB arch={arch:15s} name={name[:30]:30s} n_t={n_t}")
