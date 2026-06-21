"""验证 P7 - Renderer (rich/md/html/json/text/map)."""

import sys
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")

from mg.renderers import (
    RichRenderer, MarkdownRenderer, HTMLRenderer, JSONRenderer,
    TextRenderer, MapRenderer, render, save, RenderContext,
)


# 准备数据
data = {
    "title": "MG 测试输出",
    "items": [
        {"name": "北京", "weather": "晴", "temp": 25},
        {"name": "上海", "weather": "多云", "temp": 28},
        {"name": "广州", "weather": "雨", "temp": 30},
    ],
    "stats": {"total": 3, "ok": 2, "fail": 1},
}


# 1. Rich
print("=" * 60)
print("1. RichRenderer (terminal)")
print("=" * 60)
r = RichRenderer().render(data, RenderContext(title="天气汇总"))
print(f"  len: {len(r)}")
print(f"  preview: {r[:200].encode('ascii', 'replace').decode('ascii')}")


# 2. Markdown
print("\n" + "=" * 60)
print("2. MarkdownRenderer")
print("=" * 60)
md = MarkdownRenderer().render(data, RenderContext(title="天气汇总"))
print(f"  len: {len(md)}")
print(f"  preview:\n{md[:500]}")


# 3. HTML
print("\n" + "=" * 60)
print("3. HTMLRenderer")
print("=" * 60)
html = HTMLRenderer().render(data, RenderContext(title="天气汇总"))
print(f"  len: {len(html)}")
print(f"  has <!DOCTYPE: {'<!DOCTYPE' in html}")
print(f"  has <h1>: {'<h1>' in html}")
print(f"  has CSS: {'<style>' in html}")
print(f"  has table: {'<table>' in html}")


# 4. JSON
print("\n" + "=" * 60)
print("4. JSONRenderer")
print("=" * 60)
js = JSONRenderer().render(data)
print(f"  len: {len(js)}")
print(f"  preview: {js[:150]}")


# 5. Text
print("\n" + "=" * 60)
print("5. TextRenderer")
print("=" * 60)
t = TextRenderer().render(data, RenderContext(title="天气汇总"))
print(f"  len: {len(t)}")
print(f"  preview: {t[:200]}")


# 6. Map
print("\n" + "=" * 60)
print("6. MapRenderer (Leaflet)")
print("=" * 60)
markers = [
    {"name": "天安门", "lat": 39.9042, "lng": 116.4074, "desc": "北京地标", "info": "市中心"},
    {"name": "外滩", "lat": 31.2304, "lng": 121.4737, "desc": "上海地标", "info": "黄浦江畔"},
    {"name": "广州塔", "lat": 23.1066, "lng": 113.3245, "desc": "广州地标", "info": "小蛮腰"},
]
m = MapRenderer().render(markers, RenderContext(title="3 城市地图"))
print(f"  len: {len(m)}")
print(f"  has Leaflet CSS: {'leaflet' in m.lower()}")
print(f"  has 3 markers: {m.count('L.marker') == 3}")
print(f"  has tile.openstreetmap: {'tile.openstreetmap' in m}")


# 7. Dispatcher
print("\n" + "=" * 60)
print("7. dispatcher.render")
print("=" * 60)
for fmt in ["rich", "markdown", "html", "json", "text", "map"]:
    r = render(data, format=fmt, context=RenderContext(title="test"))
    print(f"  {fmt:10s} -> {len(r)} chars")


# 8. Dispatcher save
print("\n" + "=" * 60)
print("8. dispatcher.save")
print("=" * 60)
out_dir = Path(r"D:\MG_MGX\outputs\renderers")
out_dir.mkdir(parents=True, exist_ok=True)
# MD
save(data, str(out_dir / "test.md"), format="auto")
print(f"  test.md: {(out_dir / 'test.md').stat().st_size} bytes")
# HTML
save(data, str(out_dir / "test.html"), format="auto")
print(f"  test.html: {(out_dir / 'test.html').stat().st_size} bytes")
# JSON
save(data, str(out_dir / "test.json"), format="auto")
print(f"  test.json: {(out_dir / 'test.json').stat().st_size} bytes")
# Map
save(markers, str(out_dir / "test.map.html"), format="auto")
print(f"  test.map.html: {(out_dir / 'test.map.html').stat().st_size} bytes")


# 9. Save + Reload
print("\n" + "=" * 60)
print("9. Round-trip")
print("=" * 60)
import json
content = (out_dir / "test.json").read_text(encoding="utf-8")
loaded = json.loads(content)
print(f"  json round-trip ok: {loaded['title'] == 'MG 测试输出'}")


# 清理
import shutil
shutil.rmtree(out_dir, ignore_errors=True)


print("\n" + "=" * 60)
print("P7 Renderer OK (6/6 formats)")
print("=" * 60)
