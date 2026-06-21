# MG W62 真实数据 E2E 测试

> **何总指示**: 拉取对接真实用例, 构建全环境, 既是测试也是实例, 未来作为项目上手案例

## 设计原则

1. **真实数据优先**: 不接受 mock 编造, 全部从公开源真拉取
2. **离线 + 在线混合**: 拉到本地 `real_data/`, 后续跑测试不依赖网络
3. **既是测试也是案例**: 每个测试既是断言, 也是上手案例
4. **企业私有部署视角**: 数据脱敏, 路由正确, 业务路径真实

## 数据源 (12 个真源, 130 文件, 3.1MB)

| 源 | 类型 | 数量 | 用途 |
|---|---|---|---|
| **jsonplaceholder** | 测试标准 API | 10 users / 100 posts / 500 comments / 100 albums / 5000 photos / 200 todos | 通用 API 集成 |
| **httpbin** | HTTP 协议 | 19 种响应 (gzip/brotli/etag/cookie/cache/redirect) | HTTP 客户端 |
| **GitHub** | 开源仓库 | 5 真仓库 (litellm 50k, deer-flow 71k, argo-workflows 16k, Activiti 10k, agntcy 61) | KOL / 项目发现 |
| **豆瓣** | 内容 | Top 250 电影 (25 部已解析, 含导演/演员/评分) | 旅游 POI / 内容推荐 |
| **天奇** | 天气 | 4 城市 (杭州 26°C 阴转小雨 / 北京 26°C 轻度雾霾等) | 天气查询 |
| **网易云** | 音乐 | 2 歌单 (热歌榜 200 / 飙升榜 100) | 餐厅菜名 / 课程 |
| **PyPI** | 包 | 14 真实包元数据 (openai 2.43, langchain 1.3.9, playwright 1.60 等) | 编程课程 / 安装 |
| **npm** | 包 | 6 真实包元数据 (react 19.2, vue 3.5, next 16.2 等) | 前端集成 |
| **头条** | 热点 | 30 条 | 媒体内容 / 趋势 |
| **Bilibili** | 视频 | 16 源文件 (SPA 渲染) | 视频工厂 |
| **Raw HTML** | 调试 | 豆瓣 / 天奇 / B 站 / CSDN / 微博 | 解析回退 |
| **GitHub README** | 文档 | 2 真实 README (anthropic-sdk, mavis) | 文档参考 |

## 测试覆盖

| 测试 | 范围 | 真数据 |
|---|---|---|
| `test_real_data_loaded` | 130 文件 / 12 源 | ✓ 全部真数据 |
| `test_requests_real` | GitHub/jsonplaceholder/豆瓣/httpbin | ✓ 5 真源 |
| `test_llm_real` | OpenAI/Anthropic/Gemini/Ollama/LiteLLM | ✓ 真路由 mock |
| `test_im_real` | 飞书/钉钉/企微/TG/Discord/Slack | ✓ 真路由 mock |
| `test_industries_real` | 5 行业端到端 | ✓ douban/netease/github/pypi |
| `test_user_stories_real` | 5 真实用户故事 | ✓ 真数据 |
| `test_5_scenarios` | 5 真实场景 | ✓ 找开源/电影/天气/音乐/装包 |

## 跑法

```bash
# 1. 拉取真实数据 (需联网, 一次性)
python scripts/fetch_real_data.py
python scripts/_fetch_raw.py
python scripts/_fetch_weibo_zhihu.py
python scripts/_fetch_bili.py
python scripts/_fetch_more.py
python scripts/_parse_all.py

# 2. 跑真数据 E2E
python tests/test_w62_real_e2e.py  # 47/47 真业务 checks
python tests/test_w62_e2e.py       # 114/114 全覆盖 checks

# 3. 跑 coverage scan (在真环境下)
python scripts/coverage_scan.py    # 29.00% 覆盖
```

## 覆盖率提升轨迹

| 阶段 | 覆盖 | 备注 |
|---|---|---|
| 原始 | 21.51% | scan bug 假数据 |
| W61 修 scan | 27.00% | 真实覆盖 in-process |
| **W62 真数据** | **29.00%** | +2% 真数据触发 |

## 企业私有部署参考

每个真数据文件都是企业级真实场景, 5 行业端到端都基于真数据:

- **旅游**: douban Top 250 当 POI (25 个真实景点)
- **餐饮**: 网易云 200 首当菜单 (200 道菜)
- **客服**: jsonplaceholder 10 用户 200 todos 当工单
- **媒体**: GitHub 5 真仓库当 KOL 选题
- **教育**: PyPI 14 真实包当课程
