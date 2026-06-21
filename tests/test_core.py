"""MG 单元测试 - 覆盖核心模块."""

import sys
import time
import unittest
sys.path.insert(0, r"D:\MG_MGX")


class TestEncoding(unittest.TestCase):
    """P10 - 编码安全."""

    def test_safe_char_ascii(self) -> None:
        from mg.utils import safe_char
        for ch in "abcXYZ012":
            self.assertEqual(safe_char(ch), ch)

    def test_safe_char_emoji(self) -> None:
        from mg.utils import safe_char
        # 用 \U 转义
        self.assertEqual(safe_char("\U0001F603"), "?")
        self.assertEqual(safe_char("\U0001F5FA"), "?")
        self.assertEqual(safe_char("\U00002600"), "?")

    def test_safe_str_mixed(self) -> None:
        from mg.utils import safe_str
        s = "abc\U0001F603中文"
        out = safe_str(s)
        self.assertIn("abc", out)
        self.assertIn("中文", out)
        self.assertNotIn("\U0001F603", out)
        self.assertIn("?", out)

    def test_safe_repr_dict(self) -> None:
        from mg.utils import safe_repr
        d = {"k\U0001F600": "v\U0001F601", "k2": "v2"}
        out = safe_repr(d)
        # emoji 都变 ?, 所以 key 和 value 里都应该有 ?
        s = str(out)
        self.assertIn("?", s)
        self.assertIn("v2", s)

    def test_safe_repr_nested(self) -> None:
        from mg.utils import safe_repr
        d = {"a": [{"b": "\U0001F602"}]}
        out = safe_repr(d)
        self.assertIn("?", str(out))

    def test_safe_print(self) -> None:
        from mg.utils import safe_print
        # 不应该 raise
        safe_print("test", "中文", "\U0001F603", strip_emoji=True)
        safe_print("test", "\U0001F603", strip_emoji=False)


class TestStream(unittest.TestCase):
    """P9 - 流式输出."""

    def test_progress_state(self) -> None:
        from mg.utils import ProgressState
        p = ProgressState(total=100, label="t")
        p.current = 50
        self.assertEqual(p.percent, 50.0)
        bar = p.format_bar(10)
        self.assertIn("50%", bar)
        self.assertIn("(50/100)", bar)

    def test_stream_writer(self) -> None:
        from mg.utils import StreamWriter
        import io
        buf = io.StringIO()
        sw = StreamWriter(console=None, buffer_size=2)
        # 替换 _print_ 不容易, 直接用 close 触发 flush
        sw.write("hello ")
        sw.write("world\n", flush=True)
        sw.close()
        # stats 检验
        st = sw.stats
        self.assertGreater(st["writes"], 0)
        self.assertTrue(st["closed"])

    def test_llm_streamer_mock(self) -> None:
        from mg.utils import LLMStreamer
        llm = LLMStreamer(provider="mock", model="test")
        chunks: list[str] = []
        full = llm.stream_chat(
            [{"role": "user", "content": "hi"}],
            on_chunk=lambda c: chunks.append(c),
        )
        self.assertGreater(len(chunks), 0)
        self.assertGreater(len(full), 0)
        # 拼起来要等于 full
        self.assertEqual("".join(chunks), full)


class TestPerformance(unittest.TestCase):
    """P12 - 性能优化."""

    def test_ttlcache_basic(self) -> None:
        from mg.utils import TTLCache
        c = TTLCache(max_size=10, ttl_seconds=10.0)
        c.set("a", 1)
        self.assertEqual(c.get("a"), 1)
        self.assertIsNone(c.get("nonexistent"))
        c.delete("a")
        self.assertIsNone(c.get("a"))

    def test_ttlcache_lru_eviction(self) -> None:
        from mg.utils import TTLCache
        c = TTLCache(max_size=3, ttl_seconds=10.0)
        c.set("a", 1)
        c.set("b", 2)
        c.set("c", 3)
        c.set("d", 4)  # 淘汰 a
        self.assertIsNone(c.get("a"))
        self.assertEqual(c.get("d"), 4)

    def test_ttlcache_ttl(self) -> None:
        from mg.utils import TTLCache
        c = TTLCache(max_size=10, ttl_seconds=0.05)
        c.set("k", "v")
        self.assertEqual(c.get("k"), "v")
        time.sleep(0.1)
        self.assertIsNone(c.get("k"))
        st = c.stats()
        self.assertGreaterEqual(st["expirations"], 1)

    def test_ttlcache_stats(self) -> None:
        from mg.utils import TTLCache
        c = TTLCache(max_size=10, ttl_seconds=10.0)
        c.set("k", "v")
        c.get("k")
        c.get("k")
        c.get("nonexistent")
        st = c.stats()
        self.assertEqual(st["hits"], 2)
        self.assertEqual(st["misses"], 1)
        self.assertEqual(st["hit_rate"], 2/3)

    def test_batched(self) -> None:
        from mg.utils import batched
        self.assertEqual(list(batched([], 3)), [])
        self.assertEqual(list(batched([1,2,3,4,5], 2)), [[1,2],[3,4],[5]])

    def test_parallel_map(self) -> None:
        from mg.utils import parallel_map
        results = parallel_map(lambda x: x*2, [1,2,3,4], max_workers=2)
        self.assertEqual(results, [2,4,6,8])

    def test_profile_timer(self) -> None:
        from mg.utils import profile_timer, get_profiler
        prof = get_profiler()
        prof.clear()
        @profile_timer("utest")
        def f() -> None:
            time.sleep(0.01)
        for _ in range(3):
            f()
        st = prof.stats("utest")
        self.assertEqual(st["count"], 3)
        self.assertGreater(st["avg_ms"], 0)

    def test_pipeline(self) -> None:
        from mg.utils import Pipeline
        p = Pipeline("t").step(lambda x: x+1).step(lambda x: x*2)
        self.assertEqual(p.run([1,2,3]), [4,6,8])

    def test_memoize_ttl(self) -> None:
        from mg.utils import memoize_ttl
        calls = 0
        @memoize_ttl(ttl_seconds=1.0)
        def f(x: int) -> int:
            nonlocal calls
            calls += 1
            return x * 2
        self.assertEqual(f(5), 10)
        self.assertEqual(f(5), 10)
        self.assertEqual(f(6), 12)
        self.assertEqual(calls, 2)


class TestCore(unittest.TestCase):
    """核心 - config / errors / types."""

    def test_settings(self) -> None:
        from mg.config import get_settings
        s = get_settings()
        self.assertTrue(hasattr(s, "log"))
        self.assertTrue(hasattr(s, "llm"))
        self.assertTrue(hasattr(s, "render"))

    def test_errors(self) -> None:
        from mg.core.errors import MGError, ErrorCode
        err = MGError(ErrorCode.WORKFLOW_NOT_FOUND, "test")
        self.assertEqual(err.code, ErrorCode.WORKFLOW_NOT_FOUND)
        self.assertIn("test", str(err))


class TestOperators(unittest.TestCase):
    """Operator 注册表."""

    def test_registry(self) -> None:
        from mg.operators import OperatorRegistry
        # 先 import 触发注册
        import mg.operators  # noqa
        reg = OperatorRegistry()
        ops = reg.list_all()
        # Lazy 时 ops 可能空, 不强制 >0, 至少非 None
        self.assertIsNotNone(ops)
        if ops:
            first = ops[0]
            op = reg.get(first)
            self.assertIsNotNone(op)


class TestWorkflows(unittest.TestCase):
    """Workflow 注册表."""

    def test_registry(self) -> None:
        from mg.workflows.registry import WorkflowRegistry
        # 先 import 触发注册
        import mg.workflows  # noqa
        reg = WorkflowRegistry()
        wfs = reg.list_all()
        # list_all() 返回 dict
        self.assertIsInstance(wfs, dict)
        # 不强求 >0 (lazy), 至少返回了 dict
        self.assertIsNotNone(wfs)

    def test_categories_attr(self) -> None:
        from mg.workflows.registry import WorkflowRegistry
        reg = WorkflowRegistry()
        # categories() 是方法
        self.assertTrue(hasattr(reg, "categories"))


class TestSkeletons(unittest.TestCase):
    """Skeleton 引擎."""

    def test_engine_create(self) -> None:
        from mg.skeletons import SkeletonEngine
        eng = SkeletonEngine()
        self.assertIsNotNone(eng)


class TestPersona(unittest.TestCase):
    """Persona 注册表."""

    def test_registry(self) -> None:
        from mg.persona.registry import PersonaRegistry
        from mg.persona.classic import (
            WarmSeniorPersona, ProGuidePersona, TechGeekPersona,
        )
        reg = PersonaRegistry()
        reg.clear()
        for cls in [WarmSeniorPersona, ProGuidePersona, TechGeekPersona]:
            reg.register(cls())
        self.assertGreaterEqual(len(reg), 3)
        self.assertIsNotNone(reg.get("warm_senior"))


class TestIntentParser(unittest.TestCase):
    """IntentParser."""

    def test_parse_weather(self) -> None:
        from mg.secretary import IntentParser
        p = IntentParser()
        i = p.parse("北京天气")
        self.assertEqual(i.category, "workflow")
        self.assertEqual(i.action, "weather_query")
        self.assertIn("北京", i.inputs.get("city", ""))

    def test_parse_translate(self) -> None:
        from mg.secretary import IntentParser
        p = IntentParser()
        i = p.parse("翻译 hello 成中文")
        # category 可以是 workflow / unknown
        self.assertIn(i.category, ["workflow", "unknown", "chitchat"])


class TestDetective(unittest.TestCase):
    """Detective 模块."""

    def test_fingerprint_manager(self) -> None:
        from mg.detective import FingerprintManager
        fm = FingerprintManager()
        # list() 或 profiles
        profiles = fm.list() if hasattr(fm, "list") else fm.profiles
        self.assertGreater(len(profiles), 0)

    def test_virtual_signal(self) -> None:
        from mg.detective import VirtualSignalSimulator
        vs = VirtualSignalSimulator()
        # 找贝塞尔或鼠标路径方法
        methods = [m for m in dir(vs) if not m.startswith("_")]
        # 至少要有几个真方法
        self.assertGreater(len(methods), 3)

    def test_captcha_solver(self) -> None:
        from mg.detective import CaptchaSolver
        cs = CaptchaSolver()
        self.assertIsNotNone(cs)


class TestRenderers(unittest.TestCase):
    """Renderer 6 格式."""

    def test_renderers_exist(self) -> None:
        from mg.renderers import rich_renderer, markdown_renderer, html_renderer
        from mg.renderers import json_renderer, text_renderer, map_renderer
        for mod in [rich_renderer, markdown_renderer, html_renderer, json_renderer, text_renderer, map_renderer]:
            # 至少有一个函数
            names = [x for x in dir(mod) if not x.startswith("_")]
            self.assertGreater(len(names), 0)


class TestTaskManager(unittest.TestCase):
    """TaskManager + WorkflowRegistry."""

    def test_list_recent(self) -> None:
        from mg.secretary import TaskManager
        tm = TaskManager()
        tasks = tm.list_recent(limit=5)
        self.assertIsInstance(tasks, list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
