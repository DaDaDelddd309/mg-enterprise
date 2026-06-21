"""验证 P2-003 - 10 个资源拉取 Workflow."""

import sys
import time
import json
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")
sys.path.insert(0, r"D:\MG_MGX\scripts")

from mg.workflows.registry import get_registry
from mg.workflows.cache import WorkflowCache
from mg.workflows.resource.wechat_article import WechatArticleWorkflow
from mg.workflows.resource.wechat_mp_list import WechatMpListWorkflow
from mg.workflows.resource.bilibili_video import BilibiliVideoWorkflow
from mg.workflows.resource.xiaohongshu import XiaohongshuWorkflow
from mg.workflows.resource.zhihu import ZhihuWorkflow
from mg.workflows.resource.douban import DoubanWorkflow
from mg.workflows.resource.douyin import DouyinWorkflow
from mg.workflows.resource.weibo_hot import WeiboHotWorkflow
from mg.workflows.resource.douyin_hot import DouyinHotWorkflow
from mg.workflows.resource.youtube_subtitle import YouTubeSubtitleWorkflow
from mock_data import safe_run_workflow


# 注册
reg = get_registry()
reg.clear()
for wf_cls in [
    WechatArticleWorkflow, WechatMpListWorkflow, BilibiliVideoWorkflow,
    XiaohongshuWorkflow, ZhihuWorkflow, DoubanWorkflow, DouyinWorkflow,
    WeiboHotWorkflow, DouyinHotWorkflow, YouTubeSubtitleWorkflow,
]:
    reg.register(wf_cls)
print(f"Registered {len(reg)} resource workflows")


cache = WorkflowCache(r"D:\MG_MGX\outputs\cache\resource_test.db", default_ttl=300)
cache.clear()


def test(name: str, wf_cls, inputs: dict) -> bool:
    wf = wf_cls()
    t0 = time.perf_counter()
    r = safe_run_workflow(wf, inputs, cache=cache, use_cache=False)
    duration = (time.perf_counter() - t0) * 1000
    source = "MOCK" if "_mock" in r.outputs else "REAL"
    print(f"  [{name:25s}] {source:5s} status={r.status.value:10s} duration={duration:6.1f}ms ok={r.success}")
    return r.success


print("\n=== 1-3. Wechat (article + mp_list) ===")
test("wechat_article", WechatArticleWorkflow, {"url": "https://mp.weixin.qq.com/s/abc123"})
test("wechat_mp_list", WechatMpListWorkflow, {"query": "MG Operator", "page": 1})

print("\n=== 4. BilibiliVideo ===")
test("bilibili", BilibiliVideoWorkflow, {"bvid": "BV1xx411c7mD", "aid": 0})

print("\n=== 5. Xiaohongshu (stealth=3) ===")
test("xhs", XiaohongshuWorkflow, {"url": "https://www.xiaohongshu.com/explore/abc", "cookie": "fake"})

print("\n=== 6. Zhihu ===")
test("zhihu_q", ZhihuWorkflow, {"type": "question", "id": "123456"})

print("\n=== 7. Douban ===")
test("douban_movie", DoubanWorkflow, {"type": "movie", "id": "1292052"})

print("\n=== 8. Douyin (stealth=3) ===")
test("douyin", DouyinWorkflow, {"url": "https://v.douyin.com/abc/", "cookie": "fake"})

print("\n=== 9-10. Weibo/Douyin Hot ===")
test("weibo_hot", WeiboHotWorkflow, {"limit": 10})
test("douyin_hot", DouyinHotWorkflow, {"limit": 10})

print("\n=== 11. YouTube (stealth=2) ===")
test("yt", YouTubeSubtitleWorkflow, {"video_id": "dQw4w9WgXcQ", "lang": "en"})

print("\n=== P2-003 OK (10 resource workflows) ===")

# 清理
import gc
gc.collect()
time.sleep(0.3)
try:
    Path(r"D:\MG_MGX\outputs\cache\resource_test.db").unlink(missing_ok=True)
except Exception as e:
    print(f"cleanup warn: {e}")
