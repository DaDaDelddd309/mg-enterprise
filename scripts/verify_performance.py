"""验证 P12 - 性能优化层."""

import sys
import time
sys.path.insert(0, r"D:\MG_MGX")

from mg.utils import (
    TTLCache, lazy_property, batched, parallel_map,
    profile_timer, profile_block, get_profiler,
    Pipeline, Coalescer, memoize_ttl,
)


# ==========================================================
# 1. TTLCache
# ==========================================================
print("=" * 60)
print("1. TTLCache (TTL + LRU)")
print("=" * 60)

cache = TTLCache(max_size=3, ttl_seconds=0.5)
cache.set("a", 1)
cache.set("b", 2)
cache.set("c", 3)
print(f"  get a={cache.get('a')}, b={cache.get('b')}, c={cache.get('c')}")
cache.set("d", 4)  # 触发淘汰 a
print(f"  after LRU evict, get a={cache.get('a')} (None), d={cache.get('d')}")
print(f"  stats: {cache.stats()}")

# TTL 过期
cache2 = TTLCache(max_size=10, ttl_seconds=0.1)
cache2.set("k", "v")
print(f"  immediate: {cache2.get('k')}")
time.sleep(0.2)
print(f"  after 0.2s: {cache2.get('k')} (None, expired)")
print(f"  stats: {cache2.stats()}")


# ==========================================================
# 2. lazy_property
# ==========================================================
print("\n" + "=" * 60)
print("2. lazy_property")
print("=" * 60)

class Heavy:
    def __init__(self) -> None:
        self._calls = 0
    @lazy_property
    def expensive(self) -> int:
        self._calls += 1
        return sum(range(1000000))

h = Heavy()
t0 = time.time()
v1 = h.expensive
t1 = time.time()
v2 = h.expensive
t2 = time.time()
print(f"  first call: {t1-t0:.3f}s, second: {t2-t1:.6f}s, calls={h._calls}")
assert v1 == v2 and h._calls == 1


# ==========================================================
# 3. batched
# ==========================================================
print("\n" + "=" * 60)
print("3. batched")
print("=" * 60)

batches = list(batched(range(10), 3))
print(f"  batched(range(10), 3) = {batches}")
assert batches == [[0,1,2], [3,4,5], [6,7,8], [9]]


# ==========================================================
# 4. parallel_map
# ==========================================================
print("\n" + "=" * 60)
print("4. parallel_map")
print("=" * 60)

def slow_square(x: int) -> int:
    time.sleep(0.1)
    return x * x

items = list(range(8))
t0 = time.time()
results = parallel_map(slow_square, items, max_workers=4)
t1 = time.time()
print(f"  parallel (4 workers): {t1-t0:.2f}s, results={results}")
assert results == [i*i for i in items]


# ==========================================================
# 5. profile_timer / profile_block
# ==========================================================
print("\n" + "=" * 60)
print("5. profile_timer / profile_block")
print("=" * 60)

@profile_timer("my_func")
def my_func() -> int:
    time.sleep(0.05)
    return 42

for _ in range(5):
    my_func()

print(f"  my_func stats: {get_profiler().stats('my_func')}")

with profile_block("block_test"):
    time.sleep(0.03)
    s = sum(range(10000))

print(f"  block_test stats: {get_profiler().stats('block_test')}")


# ==========================================================
# 6. Pipeline
# ==========================================================
print("\n" + "=" * 60)
print("6. Pipeline")
print("=" * 60)

pipeline = Pipeline(name="test").step(lambda x: x * 2).step(lambda x: x + 1).step(lambda x: x * x)
results = pipeline.run([1, 2, 3])
print(f"  1->*2->+1->^2 : {results}")
# 1*2=2, +1=3, ^2=9; 2*2=4+1=5^2=25; 3*2=6+1=7^2=49
assert results == [9, 25, 49]


# ==========================================================
# 7. Coalescer
# ==========================================================
print("\n" + "=" * 60)
print("7. Coalescer")
print("=" * 60)

call_count = 0
def func(x: int) -> int:
    global call_count
    call_count += 1
    return x * 2

c = Coalescer(func, window_ms=50)
r1 = c(1)
r2 = c(1)  # 跳过
r3 = c(2)  # 不同 args, 触发
time.sleep(0.1)
r4 = c(1)  # 时间窗过, 触发
print(f"  calls: {call_count} (期望 3, 因为 1-1 合并了)")
print(f"  results: {r1}, {r2}, {r3}, {r4}")


# ==========================================================
# 8. memoize_ttl
# ==========================================================
print("\n" + "=" * 60)
print("8. memoize_ttl")
print("=" * 60)

call_count = 0
@memoize_ttl(ttl_seconds=1.0, max_size=10)
def expensive(x: int) -> int:
    global call_count
    call_count += 1
    return x * 2

v1 = expensive(5)
v2 = expensive(5)  # 缓存
v3 = expensive(6)  # 新 key
print(f"  v1={v1}, v2={v2}, v3={v3}, calls={call_count} (期望 2)")
assert call_count == 2


print("\n" + "=" * 60)
print("P12 Performance OK")
print("=" * 60)
