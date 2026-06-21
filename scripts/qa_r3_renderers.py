"""QA-R3 测所有 6 renderer 真生成 file."""
import sys, os
sys.path.insert(0, r"D:\MG_MGX")
from mg.renderers import render, save

data = {"title": "Test 报告", "content": "Hello world, 这是一段测试文本, 包含中文.", "items": ["alpha", "beta", "gamma"], "stats": {"count": 3, "avg": 0.5}}
ctx = {"title": "Test 报告", "style": "modern"}
os.makedirs("D:/MG_MGX/outputs/qa_r3", exist_ok=True)

for fmt in ["rich", "markdown", "html", "json", "text", "map"]:
    try:
        kwargs = {"format": fmt, "context": ctx}
        if fmt == "map":
            kwargs["context"] = {**ctx, "points": [
                {"lat": 39.9, "lon": 116.4, "name": "北京"},
                {"lat": 31.2, "lon": 121.5, "name": "上海"},
                {"lat": 22.5, "lon": 114.0, "name": "深圳"},
            ]}
        out = render(data, **kwargs)
        print(f"  [{fmt}] render: {len(str(out))} chars")
        ext = "txt" if fmt == "rich" else fmt
        save_path = f"D:/MG_MGX/outputs/qa_r3/render_test.{ext}"
        save(data, path=save_path, format=fmt)
        if os.path.exists(save_path):
            size = os.path.getsize(save_path)
            print(f"    saved: {save_path} ({size} bytes)")
        else:
            print(f"    NOT saved: {save_path}")
    except Exception as e:
        print(f"  [{fmt}] ERROR {type(e).__name__}: {str(e)[:300]}")
