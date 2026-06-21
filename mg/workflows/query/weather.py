"""WeatherQueryWorkflow - 中国天气网查询 (无 API key).

数据源: 中国天气网 (http://www.weather.com.cn)
实现: HTML 解析 + 城市代码映射
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep, WorkflowResult, WorkflowStatus
from mg.core.errors import ErrorCode, OperatorError


class WeatherInput(BaseModel):
    city: str = Field(default="北京", description="城市名 (中文)")
    days: int = Field(default=3, ge=1, le=7, description="预报天数")


class WeatherOutput(BaseModel):
    city: str
    city_code: str
    current: dict[str, Any]
    forecast: list[dict[str, Any]]
    source: str = "中国天气网"


# 中国天气网城市代码 (部分常用, 完整 3000+ 个可动态加载)
_CITY_CODES = {
    "北京": "101010100", "上海": "101020100", "广州": "101280101", "深圳": "101280601",
    "杭州": "101210101", "南京": "101190101", "武汉": "101200101", "成都": "101270101",
    "西安": "101110101", "重庆": "101040100", "天津": "101030100", "苏州": "101190401",
    "厦门": "101230201", "青岛": "101120201", "大连": "101070201", "三亚": "101310201",
    "哈尔滨": "101050101", "长春": "101060101", "沈阳": "101070101", "济南": "101120101",
    "郑州": "101180101", "长沙": "101250101", "福州": "101230101", "合肥": "101220101",
    "昆明": "101290101", "兰州": "101160101", "拉萨": "101140101", "乌鲁木齐": "101130101",
    "石家庄": "101090101", "太原": "101100101", "呼和浩特": "101080101", "银川": "101170101",
    "西宁": "101150101", "贵阳": "101260101", "南宁": "101300101", "海口": "101310101",
    "南昌": "101240101", "台北": "101340101", "香港": "101320101", "澳门": "101330101",
}


class WeatherQueryWorkflow(BaseWorkflow):
    name = "weather_query"
    description = "查询中国天气网天气预报 (无需 API key)"
    version = "1.0.0"
    category = "query"
    stealth = 0
    input_schema = WeatherInput
    output_schema = WeatherOutput
    cache_ttl = 1800  # 30 分钟
    max_duration = 30.0

    def define_steps(self) -> list[WorkflowStep]:
        def lookup_city_code(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            city = inputs["city"]
            code = _CITY_CODES.get(city)
            if not code:
                # 尝试模糊匹配
                for k, v in _CITY_CODES.items():
                    if city in k or k in city:
                        return {"city_code": v, "matched_city": k}
                raise OperatorError(
                    f"City not found: {city!r}. Supported: {list(_CITY_CODES.keys())[:10]}...",
                    code=ErrorCode.WORKFLOW_INVALID_INPUT,
                )
            return {"city_code": code, "matched_city": city}

        def fetch_weather(
            ctx: WorkflowContext,
            lookup_city_code: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            import urllib.request
            code = lookup_city_code["city_code"]
            url = f"http://www.weather.com.cn/weather/{code}.shtml"
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                raise OperatorError(
                    f"Fetch weather failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            # 解析当前温度
            temp_match = re.search(r'<span class="tmp">(-?\d+)℃</span>', html)
            current_temp = int(temp_match.group(1)) if temp_match else None
            # 解析天气描述
            weather_match = re.search(
                r'<span class="weather">([^<]+)</span>', html
            )
            current_weather = weather_match.group(1).strip() if weather_match else "未知"
            # 解析 7 天预报 (简版) - 中国天气网 7 天预报在 div[id="7d"] 里
            forecast = []
            # 新版页面结构: <li class="sky"> ... <h1>1日</h1>...<p class="wea">晴</p>...<span class="tem"><em>20</em>/<i>30</i></span>
            day_blocks = re.findall(
                r'<li[^>]*class="sky"[^>]*>(.*?)</li>', html, re.DOTALL,
            )
            for block in day_blocks[: inputs["days"] + 7]:
                date_m = re.search(r'<h1[^>]*>([^<]+)</h1>', block)
                cond_m = re.search(r'<p[^>]*class="wea"[^>]*>([^<]+)</p>', block)
                temp_m = re.search(
                    r'<span[^>]*class="tem"[^>]*>.*?<em>(-?\d+)</em>.*?<i>(-?\d+)</i>',
                    block, re.DOTALL,
                )
                if date_m and cond_m and temp_m:
                    forecast.append({
                        "date": date_m.group(1).strip(),
                        "condition": cond_m.group(1).strip(),
                        "temp_low": int(temp_m.group(1)),
                        "temp_high": int(temp_m.group(2)),
                    })
                    if len(forecast) >= inputs["days"]:
                        break
            return {
                "current_temp": current_temp,
                "current_weather": current_weather,
                "forecast": forecast,
                "raw_html_length": len(html),
            }

        def format_output(
            ctx: WorkflowContext,
            lookup_city_code: dict[str, Any],
            fetch_weather: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            return {
                "city": inputs["city"],
                "city_code": lookup_city_code["city_code"],
                "current": {
                    "temp": fetch_weather["current_temp"],
                    "weather": fetch_weather["current_weather"],
                },
                "forecast": fetch_weather["forecast"],
            }

        return [
            WorkflowStep(name="lookup_city_code", action=lookup_city_code, max_retries=2),
            WorkflowStep(name="fetch_weather", action=fetch_weather, depends_on=["lookup_city_code"], max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["lookup_city_code", "fetch_weather"]),
        ]


__all__ = ["WeatherQueryWorkflow", "WeatherInput", "WeatherOutput"]
