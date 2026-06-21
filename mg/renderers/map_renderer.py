"""MapRenderer - 地图 (Leaflet + OSM, 离线, 无 API key)."""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from typing import Any, Optional

from mg.renderers.base import BaseRenderer, RenderContext


_MAP_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{{ title }}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<style>
body { margin: 0; font-family: -apple-system, sans-serif; }
#map { width: 100%; height: 100vh; }
.info { position: absolute; top: 10px; right: 10px; background: white; padding: 12px; border-radius: 6px; box-shadow: 0 2px 8px rgba(0,0,0,0.15); z-index: 1000; max-width: 280px; }
.info h3 { margin: 0 0 8px 0; color: #2563eb; }
.marker-list { max-height: 200px; overflow-y: auto; font-size: 0.9em; }
</style>
</head>
<body>
<div class="info">
  <h3>{{ title }}</h3>
  <div>标记数: <strong>{{ count }}</strong></div>
  <div class="marker-list">{{ marker_list | safe }}</div>
</div>
<div id="map"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
var markers = {{ markers | safe }};
var map = L.map('map').setView(markers[0] ? [markers[0].lat, markers[0].lng] : [39.9042, 116.4074], {{ zoom }});
L.tileLayer('https://{{ tile_server }}/{z}/{x}/{y}.png', {
  attribution: '&copy; OpenStreetMap',
  maxZoom: 19,
}).addTo(map);
markers.forEach(function(m) {
  var marker = L.marker([m.lat, m.lng]).addTo(map);
  var popup = '<b>' + (m.name || '标记') + '</b>';
  if (m.desc) popup += '<br>' + m.desc;
  if (m.info) popup += '<br><small>' + m.info + '</small>';
  marker.bindPopup(popup);
});
</script>
</body>
</html>
"""


class MapRenderer(BaseRenderer):
    """地图渲染 (Leaflet + OSM, 在线 tile).

    数据格式: list[{name, lat, lng, desc, info}, ...]
    """

    format = "map"

    def __init__(self) -> None:
        from jinja2 import Environment
        self.env = Environment()
        self.template = self.env.from_string(_MAP_TEMPLATE)

    def render(self, data: Any, context: Optional[RenderContext] = None) -> str:
        ctx = context or RenderContext()
        # 标准化 markers
        if isinstance(data, list):
            markers = data
        elif isinstance(data, dict) and "markers" in data:
            markers = data["markers"]
        else:
            markers = []
        # 默认中国中心
        marker_list_html = "<br>".join(
            f"• {m.get('name', '?')}" for m in markers[:20]
        )
        return self.template.render(
            title=ctx.title or "MG Map",
            count=len(markers),
            markers=json.dumps(markers, ensure_ascii=False),
            marker_list=marker_list_html,
            zoom=ctx.metadata.get("zoom", 11),
            tile_server=ctx.metadata.get("tile_server", "tile.openstreetmap.org"),
        )


__all__ = ["MapRenderer"]
