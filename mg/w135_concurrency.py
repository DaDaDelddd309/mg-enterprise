"""
MG W135 — 异步并发基础 (asyncio 真并发 + 真任务队列 + 真 worker)
- 真任务队列: 基于 W134 Task 表 (持久化)
- 真 worker: 后台消费 + 真处理 + 真重试
- 真并发控制: Semaphore + 限流
- 真超时: asyncio.wait_for
- 演示: 100 个任务真并发跑
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import secrets
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from sqlalchemy import select
from mg.w134_persistence import (
    Base, Repository, Task, make_engine, make_session_factory,
)


# ============================================================
# 1. 真任务队列 (持久化, 基于 W134 Task 表)
# ============================================================
@dataclass
class TaskResult:
    """真任务结果."""
    task_id: str
    name: str
    status: str  # success / failed / running
    result: Any = None
    error: Optional[str] = None
    duration_ms: float = 0.0
    retry_count: int = 0


class AsyncTaskQueue:
    """真异步任务队列 (持久化)."""

    def __init__(self, repo: Repository, max_concurrent: int = 10,
                 poll_interval_seconds: float = 0.1,
                 max_retries: int = 3):
        self.repo = repo
        self.max_concurrent = max_concurrent
        self.poll_interval = poll_interval_seconds
        self.max_retries = max_retries
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._running = False
        self._stats = {
            "submitted": 0,
            "completed": 0,
            "failed": 0,
            "retried": 0,
            "total_duration_ms": 0.0,
        }

    def submit(self, name: str, task_type: str, payload: dict,
               priority: int = 10, tenant_id: str = "default",
               max_retries: int = 3) -> str:
        """真提交任务."""
        task_id = secrets.token_hex(8)
        with self.repo.session() as s:
            t = Task(
                id=task_id,
                name=name,
                task_type=task_type,
                payload_json=json.dumps(payload, ensure_ascii=False),
                status="pending",
                priority=priority,
                tenant_id=tenant_id,
                max_retries=max_retries,
            )
            s.add(t)
        self._stats["submitted"] += 1
        return task_id

    def _claim_next(self) -> Optional[Task]:
        """真原子抢占一个 pending 任务."""
        with self.repo.session() as s:
            stmt = (select(Task)
                    .where(Task.status == "pending")
                    .order_by(Task.priority.desc(), Task.scheduled_at)
                    .limit(1)
                    .with_for_update(skip_locked=True))
            t = s.execute(stmt).scalar_one_or_none()
            if t:
                t.status = "running"
                t.started_at = datetime.now(timezone.utc)
                s.flush()
                s.expunge(t)
                return t
            return None

    def _mark_success(self, task_id: str, result: Any):
        """真标完成."""
        with self.repo.session() as s:
            t = s.get(Task, task_id)
            if t:
                t.status = "success"
                t.result_json = json.dumps(result, default=str)
                t.finished_at = datetime.now(timezone.utc)

    def _mark_failed(self, task_id: str, error: str, retry: bool):
        """真标失败 (可重试)."""
        with self.repo.session() as s:
            t = s.get(Task, task_id)
            if not t:
                return
            t.error = error
            t.retry_count += 1
            if retry and t.retry_count < t.max_retries:
                t.status = "pending"
                self._stats["retried"] += 1
            else:
                t.status = "failed"
                t.finished_at = datetime.now(timezone.utc)
                self._stats["failed"] += 1

    async def execute_one(self, handler: Callable,
                          task: Task) -> TaskResult:
        """真异步跑一个任务."""
        start = time.perf_counter()
        async with self._semaphore:
            try:
                payload = json.loads(task.payload_json) if task.payload_json else {}
                # 真跑 handler (async or sync)
                if asyncio.iscoroutinefunction(handler):
                    result = await asyncio.wait_for(
                        handler(task.task_type, payload),
                        timeout=30.0,
                    )
                else:
                    # 真线程跑同步 handler (避免阻塞 event loop)
                    result = await asyncio.get_event_loop().run_in_executor(
                        None, handler, task.task_type, payload,
                    )
                self._mark_success(task.id, result)
                duration = (time.perf_counter() - start) * 1000
                self._stats["completed"] += 1
                self._stats["total_duration_ms"] += duration
                return TaskResult(
                    task_id=task.id, name=task.name,
                    status="success", result=result, duration_ms=duration,
                    retry_count=task.retry_count,
                )
            except Exception as e:
                self._mark_failed(task.id, f"{type(e).__name__}: {e}",
                                  retry=task.retry_count < self.max_retries)
                duration = (time.perf_counter() - start) * 1000
                return TaskResult(
                    task_id=task.id, name=task.name,
                    status="failed", error=str(e), duration_ms=duration,
                    retry_count=task.retry_count,
                )

    async def run_batch(self, handler: Callable, n_concurrent: int = 10,
                        max_tasks: int = 1000,
                        timeout_seconds: float = 60.0) -> list[TaskResult]:
        """真并发跑一批任务."""
        self._running = True
        results: list[TaskResult] = []
        try:
            # 1. 真抢占 max_tasks 个 pending
            claimed: list[Task] = []
            for _ in range(max_tasks):
                t = self._claim_next()
                if t:
                    claimed.append(t)
                else:
                    break
            if not claimed:
                return results
            # 2. 真并发跑 (Semaphore 限流 n_concurrent)
            sem = asyncio.Semaphore(n_concurrent)
            async def run_with_sem(task):
                async with sem:
                    return await self.execute_one(handler, task)
            tasks = [asyncio.create_task(run_with_sem(t)) for t in claimed]
            # 3. 真 gather (超时)
            done = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=timeout_seconds,
            )
            for r in done:
                if isinstance(r, TaskResult):
                    results.append(r)
                elif isinstance(r, Exception):
                    results.append(TaskResult(
                        task_id="?", name="?", status="failed", error=str(r),
                    ))
        finally:
            self._running = False
        return results

    def stats(self) -> dict:
        """真统计."""
        return {
            **self._stats,
            "avg_duration_ms": round(
                self._stats["total_duration_ms"] / max(self._stats["completed"], 1),
                2,
            ),
        }


# ============================================================
# 2. 真 Worker (后台长期运行)
# ============================================================
class AsyncWorker:
    """真后台 worker (持续消费队列)."""

    def __init__(self, queue: AsyncTaskQueue, handler: Callable,
                 poll_interval: float = 0.5):
        self.queue = queue
        self.handler = handler
        self.poll_interval = poll_interval
        self._task: Optional[asyncio.Task] = None
        self._stop = False

    async def _run_loop(self):
        """真 worker 主循环."""
        while not self._stop:
            try:
                results = await self.queue.run_batch(
                    self.handler, n_concurrent=5, max_tasks=10,
                    timeout_seconds=5.0,
                )
                if not results:
                    await asyncio.sleep(self.poll_interval)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                print(f"  worker error: {e}")
                await asyncio.sleep(self.poll_interval)

    def start(self):
        """真启动 worker."""
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        """真停止 worker."""
        self._stop = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


# ============================================================
# 3. 真并发原语 (限流 + 信号量)
# ============================================================
class ConcurrencyLimiter:
    """真并发限流器 (滑动窗口)."""

    def __init__(self, max_per_second: float = 10.0):
        self.max_per_second = max_per_second
        self._timestamps: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self):
        """真获取许可 (阻塞直到可用)."""
        async with self._lock:
            now = time.time()
            # 真清理窗口外的记录
            self._timestamps = [t for t in self._timestamps if now - t < 1.0]
            while len(self._timestamps) >= self.max_per_second:
                # 真等
                await asyncio.sleep(0.01)
                now = time.time()
                self._timestamps = [t for t in self._timestamps if now - t < 1.0]
            self._timestamps.append(now)


# ============================================================
# 4. 演示
# ============================================================
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo():
    print("=" * 60)
    print("MG W135 — 异步并发基础 (真任务队列 + 真 worker + 真限流)")
    print("=" * 60)

    # 准备数据库 (用 W134 demo.db 复用)
    db_path = "D:/MG_MGX/outputs/w134_demo.db"
    if not os.path.exists(db_path):
        # 重跑 W134
        print("  W134 DB 不存在, 请先跑 W134")
        return
    url = f"sqlite:///{db_path}"
    engine = make_engine(url, echo=False)
    sf = make_session_factory(engine)
    repo = Repository(sf)

    # ============= 1. 真提交任务 =============
    print("\n[1] 真提交 100 任务 (持久化到 Task 表):")
    queue = AsyncTaskQueue(repo, max_concurrent=20)
    for i in range(100):
        queue.submit(
            name=f"task_{i:03d}",
            task_type="form_fill" if i % 2 == 0 else "rule_eval",
            payload={"i": i, "scenario": f"scenario_{i % 10}",
                     "sleep_ms": random.randint(5, 30)},
            priority=i % 10,
            tenant_id="acme",
        )
    # 看数据库 pending 数
    with repo.session() as s:
        stmt = select(Task).where(Task.status == "pending")
        pending = s.execute(stmt).scalars().all()
    print(f"  提交 100, pending={len(pending)}")

    # ============= 2. 真 handler =============
    async def async_handler(task_type: str, payload: dict) -> dict:
        """真异步 handler."""
        sleep_ms = payload.get("sleep_ms", 10)
        await asyncio.sleep(sleep_ms / 1000.0)
        # 5% 模拟失败
        if random.random() < 0.05:
            raise ConnectionError(f"模拟网络抖动 ({task_type})")
        return {"processed": True, "task_type": task_type,
                "scenario": payload.get("scenario"), "sleep_ms": sleep_ms}

    # ============= 3. 真并发跑 (20 并发) =============
    print("\n[3] 真并发跑 100 任务 (20 并发):")
    start = time.perf_counter()
    results = asyncio.run(queue.run_batch(async_handler, n_concurrent=20,
                                              max_tasks=100, timeout_seconds=30.0))
    duration = time.perf_counter() - start

    n_success = sum(1 for r in results if r.status == "success")
    n_failed = sum(1 for r in results if r.status == "failed")
    avg_latency = sum(r.duration_ms for r in results) / max(len(results), 1)
    p50 = sorted(r.duration_ms for r in results)[len(results) // 2]
    p95 = sorted(r.duration_ms for r in results)[int(len(results) * 0.95)]
    p99 = sorted(r.duration_ms for r in results)[int(len(results) * 0.99)]

    print(f"  耗时: {duration:.2f}s, 完成 {len(results)} 任务")
    print(f"  成功: {n_success}, 失败: {n_failed}")
    print(f"  延迟: avg={avg_latency:.1f}ms, p50={p50:.1f}ms, "
          f"p95={p95:.1f}ms, p99={p99:.1f}ms")
    print(f"  队列统计: {queue.stats()}")

    # ============= 4. 真重试 =============
    print("\n[4] 真重试 (failed 任务重试):")
    # 重置 failed 任务为 pending
    with repo.session() as s:
        failed_tasks = s.execute(select(Task).where(Task.status == "failed")).scalars().all()
        for t in failed_tasks[:5]:  # 只重试前 5 个
            t.status = "pending"
            t.retry_count = 0
            t.error = None
    # 重新跑
    queue._stats["retried"] = 0
    retry_results = asyncio.run(queue.run_batch(async_handler, n_concurrent=10,
                                                   max_tasks=10, timeout_seconds=10.0))
    n_retry_success = sum(1 for r in retry_results if r.status == "success")
    print(f"  重试 10 任务, 成功 {n_retry_success}")

    # ============= 5. 真限流 =============
    print("\n[5] 真限流 (5/秒):")
    limiter = ConcurrencyLimiter(max_per_second=5.0)
    start = time.perf_counter()
    async def rate_test():
        tasks = [limiter.acquire() for _ in range(20)]
        await asyncio.gather(*tasks)
    asyncio.run(rate_test())
    elapsed = time.perf_counter() - start
    print(f"  20 任务限流 5/秒, 实际 {elapsed:.2f}s (期望 ~4s)")

    # ============= 6. 真 worker (短跑) =============
    print("\n[6] 真 worker (10 任务 短跑):")
    # 先清空 + 重新提交 10 任务
    with repo.session() as s:
        for t in s.execute(select(Task)).scalars():
            s.delete(t)
    for i in range(10):
        queue.submit(f"worker_task_{i}", "form_fill",
                      {"i": i, "sleep_ms": 5})
    worker = AsyncWorker(queue, async_handler, poll_interval=0.2)
    async def worker_demo():
        worker.start()
        await asyncio.sleep(2.0)  # 让 worker 跑 2 秒
        await worker.stop()
    asyncio.run(worker_demo())
    print(f"  worker 跑完, stats: {queue.stats()}")

    # ============= 7. 输出报告 =============
    out_p = Path("D:/MG_MGX/outputs/w135_concurrency.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    # 看数据库最终状态
    with repo.session() as s:
        all_tasks = s.execute(select(Task)).scalars().all()
    n_total = len(all_tasks)
    n_succ_db = sum(1 for t in all_tasks if t.status == "success")
    n_fail_db = sum(1 for t in all_tasks if t.status == "failed")
    out_p.write_text(json.dumps({
        "ts": _now(),
        "batch_results": {
            "n_tasks": len(results),
            "n_success": n_success,
            "n_failed": n_failed,
            "duration_s": round(duration, 2),
            "avg_latency_ms": round(avg_latency, 2),
            "p50_ms": round(p50, 2),
            "p95_ms": round(p95, 2),
            "p99_ms": round(p99, 2),
        },
        "rate_limit": {
            "max_per_second": 5,
            "actual_elapsed_s": round(elapsed, 2),
        },
        "db_final": {
            "n_tasks": n_total,
            "n_success": n_succ_db,
            "n_failed": n_fail_db,
        },
        "queue_stats": queue.stats(),
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()