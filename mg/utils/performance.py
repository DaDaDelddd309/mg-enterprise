"""MG Performance - 性能优化层.

提供:
    - TTLCache: 智能 TTL + LRU 缓存
    - lazy_property: 懒加载属性
    - batched: 批量执行工具
    - parallel_map: 并行 map (ThreadPool / ProcessPool)
    - profile_timer: 性能计时装饰器
    - profile_block: 性能计时 context manager
    - Pipeline: 流式 pipeline
    - coalesce: 合并连续相同操作 (防抖)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import functools
import threading
import time
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, Iterable, Optional, TypeVar

T = TypeVar("T")


# ==========================================================
# TTLCache - 智能 TTL + LRU
# ==========================================================

class TTLCache(Generic[T]):
    """带 TTL 的 LRU 缓存.

    特性:
        - TTL 过期
        - LRU 淘汰
        - 线程安全
        - 命中率统计
    """

    def __init__(self, max_size: int = 128, ttl_seconds: float = 300.0) -> None:
        self._max = max_size
        self._ttl = ttl_seconds
        self._data: dict[Any, tuple[T, float]] = {}
        self._order: list[Any] = []  # LRU 顺序
        self._lock = threading.RLock()
        # 统计
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._expirations = 0

    def get(self, key: Any, default: Any = None) -> Any:
        with self._lock:
            # 防御: 不可 hashable key
            try:
                hash(key)
            except TypeError:
                self._misses += 1
                return default
            if key not in self._data:
                self._misses += 1
                return default
            value, ts = self._data[key]
            now = time.time()
            if now - ts > self._ttl:
                del self._data[key]
                try:
                    self._order.remove(key)
                except ValueError:
                    pass
                self._misses += 1
                self._expirations += 1
                return default
            # LRU 更新
            try:
                self._order.remove(key)
            except ValueError:
                pass
            self._order.append(key)
            self._hits += 1
            return value

    def set(self, key: Any, value: T) -> None:
        with self._lock:
            # 防御: 不可 hashable key
            try:
                hash(key)
            except TypeError:
                return
            now = time.time()
            if key in self._data:
                self._data[key] = (value, now)
                try:
                    self._order.remove(key)
                except ValueError:
                    pass
                self._order.append(key)
                return
            # 满则淘汰
            if self._max <= 0:
                return  # max=0 啥也不存
            if len(self._data) >= self._max:
                try:
                    oldest = self._order.pop(0)
                    del self._data[oldest]
                    self._evictions += 1
                except (IndexError, KeyError):
                    pass
            self._data[key] = (value, now)
            self._order.append(key)

    def delete(self, key: Any) -> None:
        with self._lock:
            if key in self._data:
                del self._data[key]
                try:
                    self._order.remove(key)
                except ValueError:
                    pass

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._order.clear()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            return {
                "size": len(self._data),
                "max": self._max,
                "ttl": self._ttl,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "expirations": self._expirations,
                "hit_rate": (self._hits / total) if total > 0 else 0.0,
            }

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: Any) -> bool:
        return key in self._data


# ==========================================================
# lazy_property - 懒加载属性
# ==========================================================

class lazy_property:
    """线程安全的懒加载属性装饰器."""

    def __init__(self, func: Callable) -> None:
        self.func = func
        self.name = func.__name__
        self.lock = threading.Lock()

    def __get__(self, obj: Any, objtype: Any = None) -> Any:
        if obj is None:
            return self
        attr = f"_lazy_{self.name}"
        if not hasattr(obj, attr):
            with self.lock:
                if not hasattr(obj, attr):
                    setattr(obj, attr, self.func(obj))
        return getattr(obj, attr)


# ==========================================================
# 批量 + 并行
# ==========================================================

def batched(iterable: Iterable[T], batch_size: int) -> Iterable[list[T]]:
    """将 iterable 切成 batch."""
    batch: list[T] = []
    for item in iterable:
        batch.append(item)
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def parallel_map(
    func: Callable[[T], Any],
    items: Iterable[T],
    max_workers: int = 4,
    use_process: bool = False,
) -> list[Any]:
    """并行 map."""
    items = list(items)
    if not items:
        return []
    ExecutorCls = ProcessPoolExecutor if use_process else ThreadPoolExecutor
    results: list[Any] = [None] * len(items)
    with ExecutorCls(max_workers=max_workers) as ex:
        futures = {
            ex.submit(func, item): i
            for i, item in enumerate(items)
        }
        for fut in as_completed(futures):
            i = futures[fut]
            try:
                results[i] = fut.result()
            except Exception as e:
                results[i] = e
    return results


# ==========================================================
# 性能计时
# ==========================================================

@dataclass
class ProfileRecord:
    """单次 profile 记录."""
    name: str
    duration_ms: float
    timestamp: float = field(default_factory=time.time)
    extra: dict[str, Any] = field(default_factory=dict)


class Profiler:
    """全局 profiler."""

    def __init__(self, max_records: int = 10000) -> None:
        self._records: list[ProfileRecord] = []
        self._max = max_records
        self._lock = threading.Lock()

    def record(self, name: str, duration_ms: float, **extra: Any) -> None:
        with self._lock:
            self._records.append(ProfileRecord(name=name, duration_ms=duration_ms, extra=extra))
            if len(self._records) > self._max:
                self._records = self._records[-self._max:]

    def stats(self, name: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            records = [r for r in self._records if name is None or r.name == name]
            if not records:
                return {"count": 0}
            durations = [r.duration_ms for r in records]
            return {
                "count": len(records),
                "min_ms": min(durations),
                "max_ms": max(durations),
                "avg_ms": sum(durations) / len(durations),
                "total_ms": sum(durations),
                "p50_ms": sorted(durations)[len(durations) // 2],
                "p99_ms": sorted(durations)[int(len(durations) * 0.99)] if len(durations) > 1 else durations[0],
            }

    def clear(self) -> None:
        with self._lock:
            self._records.clear()


_global_profiler = Profiler()


def profile_timer(name: str = "", **extra: Any) -> Callable:
    """装饰器: 计时并记录到全局 profiler."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            t0 = time.time()
            try:
                return func(*args, **kwargs)
            finally:
                dt = (time.time() - t0) * 1000
                _global_profiler.record(name or func.__name__, dt, **extra)
        return wrapper
    return decorator


@contextmanager
def profile_block(name: str, **extra: Any):
    """Context manager: 计时块."""
    t0 = time.time()
    try:
        yield
    finally:
        dt = (time.time() - t0) * 1000
        _global_profiler.record(name, dt, **extra)


def get_profiler() -> Profiler:
    return _global_profiler


# ==========================================================
# Pipeline - 流式 pipeline
# ==========================================================

class Pipeline:
    """流式数据 pipeline.

    支持:
        - step 链式
        - 每个 step 可异步
        - 自动 batch
        - 错误跳过 (可选)
    """

    def __init__(self, name: str = "pipeline", skip_errors: bool = True) -> None:
        self.name = name
        self.skip_errors = skip_errors
        self._steps: list[Callable] = []

    def step(self, func: Callable) -> "Pipeline":
        self._steps.append(func)
        return self

    def run(self, items: Iterable[T], max_workers: int = 1) -> list[Any]:
        """运行 pipeline."""
        data = list(items)
        for step in self._steps:
            if max_workers > 1:
                data = parallel_map(step, data, max_workers=max_workers)
            else:
                new_data: list[Any] = []
                for item in data:
                    try:
                        r = step(item)
                        new_data.append(r)
                    except Exception as e:
                        if self.skip_errors:
                            new_data.append(e)
                        else:
                            raise
                data = new_data
        return data


# ==========================================================
# Coalesce - 防抖合并
# ==========================================================

class Coalescer:
    """合并连续相同操作 (防抖)."""

    def __init__(self, func: Callable, window_ms: float = 50.0) -> None:
        self.func = func
        self.window = window_ms / 1000.0
        self._last_call = 0.0
        self._last_args: tuple = ()
        self._lock = threading.Lock()

    def __call__(self, *args: Any) -> Any:
        with self._lock:
            now = time.time()
            if args == self._last_args and (now - self._last_call) < self.window:
                return None  # 跳过
            self._last_call = now
            self._last_args = args
        return self.func(*args)


# ==========================================================
# 智能 memoize (跨进程不安全, 线程安全)
# ==========================================================

def memoize_ttl(ttl_seconds: float = 300.0, max_size: int = 256) -> Callable:
    """带 TTL 的 memoize 装饰器."""
    cache: TTLCache = TTLCache(max_size=max_size, ttl_seconds=ttl_seconds)

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                # 防御 unhashable: 把每个 arg hash 一遍
                for a in args:
                    hash(a)
                for k in kwargs:
                    hash(k)
                key = (args, tuple(sorted(kwargs.items())))
            except TypeError:
                return func(*args, **kwargs)
            cached = cache.get(key)
            if cached is not None and not isinstance(cached, _Sentinel):
                return cached
            result = func(*args, **kwargs)
            cache.set(key, result)
            return result
        wrapper._cache = cache  # type: ignore
        return wrapper
    return decorator


class _Sentinel:
    pass


__all__ = [
    "TTLCache",
    "lazy_property",
    "batched",
    "parallel_map",
    "ProfileRecord",
    "Profiler",
    "profile_timer",
    "profile_block",
    "get_profiler",
    "Pipeline",
    "Coalescer",
    "memoize_ttl",
]
