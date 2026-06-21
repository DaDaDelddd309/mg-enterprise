"""验证 P9 + P10 - Stream + Encoding Safety."""

import sys
import time
sys.path.insert(0, r"D:\MG_MGX")

from mg.utils import (
    safe_char, safe_str, safe_repr, safe_print,
    MGConsole, default_console, set_console_utf8,
    StreamWriter, StreamType, StreamEvent,
    LiveProgress, ProgressState, LLMStreamer,
)


# emoji 用 \U 转义, 避免 GBK 干扰源文件
E_FACE = "\U0001F603"   # grinning face
E_MAP = "\U0001F5FA"    # world map
E_SUN = "\U00002600"    # sun
E_PIN = "\U0001F4CD"    # pin


# ==========================================================
# 1. Encoding Safety
# ==========================================================
print("=" * 60)
print("1. Encoding Safety (P10)")
print("=" * 60)

# 单字符
print(f"  safe_char('A') = {safe_char('A')!r}")
print(f"  safe_char('Z') = {safe_char('Z')!r}")
print(f"  safe_char('z') = {safe_char('z')!r}")
print(f"  safe_char('0') = {safe_char('0')!r}")
print(f"  safe_char(' ') = {safe_char(' ')!r}")
print(f"  safe_char('9') = {safe_char('9')!r}")
print(f"  safe_char('9') = {safe_char('9')!r}")
# emoji
print(f"  safe_char(E_FACE) = {safe_char(E_FACE)!r}")
print(f"  safe_char(E_MAP) = {safe_char(E_MAP)!r}")
print(f"  safe_char(E_SUN) = {safe_char(E_SUN)!r}")

# 字符串
text = f"Hello {E_FACE} 天气地图 {E_MAP} [MOCK] 中英混排"
print(f"  safe_str(...) = {safe_str(text)!r}")

# dict/list 递归
data = {
    "name": f"北京{E_FACE}",
    "weather": f"晴{E_SUN}",
    "forecast": [f"周一{E_PIN}", "周二", {"rain": f"雨夹雪{E_MAP}"}],
    f"key_{E_FACE}": "x",
}
print(f"  safe_repr(dict) = {safe_repr(data)!r}")

# 安全打印
safe_print(f"[print] emoji stripped: {E_FACE} + 中文 + ASCII")
safe_print("[print2] dict: ", safe_repr(data))


# ==========================================================
# 2. MGConsole
# ==========================================================
print("\n" + "=" * 60)
print("2. MGConsole (跨平台 rich)")
print("=" * 60)

c = MGConsole(force_ascii=True, width=80)
c.print(f"[c1] 这是一个测试 [with emoji {E_FACE}]")
c.print(f"[c2] dict: {data}")
c.rule("Section")
c.print("[c3] 后面的内容 OK")
print(f"  console.raw is None? {c.raw is None}")


# ==========================================================
# 3. StreamWriter
# ==========================================================
print("\n" + "=" * 60)
print("3. StreamWriter (流式缓冲)")
print("=" * 60)

sw = StreamWriter(console=c, buffer_size=3)
sw.write("[1] first chunk ")
sw.write("[2] second ")
sw.write("[3] third\n", flush=True)
sw.write("[4] buffered (3 chunks then flush)\n", flush=True)
sw.write("[5] ")
sw.write("[6] ")
sw.write("[7] flushed by buffer\n", flush=True)
sw.close()
print(f"  stats: {sw.stats}")


# ==========================================================
# 4. ProgressState
# ==========================================================
print("\n" + "=" * 60)
print("4. ProgressState (进度跟踪)")
print("=" * 60)

p = ProgressState(total=100, label="Test")
for i in [10, 25, 50, 75, 100]:
    p.current = i
    p.last_update = time.time()
    print(f"  {p.format_bar(20)} elapsed={p.elapsed:.1f}s")


# ==========================================================
# 5. LiveProgress
# ==========================================================
print("\n" + "=" * 60)
print("5. LiveProgress (实时进度)")
print("=" * 60)

with LiveProgress(total=5, label="Live test") as lp:
    for i in range(1, 6):
        time.sleep(0.1)
        lp.update(i, f"step {i}")


# ==========================================================
# 6. LLMStreamer (mock)
# ==========================================================
print("\n" + "=" * 60)
print("6. LLMStreamer (mock 流式)")
print("=" * 60)

llm = LLMStreamer(provider="mock", model="test-model")
chunks: list[str] = []
def on_chunk(c: str) -> None:
    chunks.append(c)
    safe_print(f"[chunk] {c!r}", end="")
result = llm.stream_chat(
    [{"role": "user", "content": "Hello, this is a test of streaming output. Are you working correctly?"}],
    on_chunk=on_chunk,
)
safe_print(f"\n  total chars: {len(result)}, chunks: {len(chunks)}")


print("\n" + "=" * 60)
print("P9 + P10 OK")
print("=" * 60)
