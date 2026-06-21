"""W78 自研 MLOpsLite (轻量级 ML 运维).

何总: 真 MLOps 想办法做出来.
  之前: 缺训练/微调/部署 (GPU 16GB + RTX 4060 8GB 不够).
  W78: 自研轻量级 MLOps:
    1. 模型版本管理 (model registry - 类似 MLflow)
    2. 数据集版本 (DVC 简化)
    3. 实验跟踪 (params + metrics + tags)
    4. checkpoint 管理 (save/load + metadata)
    5. 训练指标 (loss / accuracy 跟踪)
    6. 模型对比 (compare runs)
    7. 部署导出 (ONNX/TorchScript 简化)

不是真 MLflow/Weights&Biases/Kubeflow (本地资源不够), 是轻量级 MLOps.
但接口一致: model registry, run tracking, checkpoint.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


# ============================================================
# 模型注册表 (Model Registry)
# ============================================================
class ModelRegistry:
    """模型注册表 (类似 MLflow Model Registry)."""

    def __init__(self, store_dir: str = None):
        self.store_dir = Path(store_dir) if store_dir else Path("D:/MG_MGX/mlops_store")
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.store_dir / "registry.db"
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS models (
                    name TEXT,
                    version INTEGER,
                    stage TEXT,
                    created_at REAL,
                    metadata_json TEXT,
                    PRIMARY KEY (name, version)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    experiment TEXT,
                    status TEXT,
                    started_at REAL,
                    finished_at REAL,
                    params_json TEXT,
                    metrics_json TEXT,
                    tags_json TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    path TEXT,
                    created_at REAL,
                    metrics_json TEXT,
                    metadata_json TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS datasets (
                    dataset_id TEXT PRIMARY KEY,
                    name TEXT,
                    version INTEGER,
                    hash TEXT,
                    path TEXT,
                    created_at REAL,
                    metadata_json TEXT
                )
            """)

    def register_model(self, name: str, metadata: dict = None) -> int:
        """注册新模型版本, 返 version."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT MAX(version) FROM models WHERE name = ?", (name,)
            ).fetchone()
            version = (row[0] or 0) + 1
            conn.execute("""
                INSERT INTO models (name, version, stage, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?)
            """, (name, version, "staging", time.time(),
                  json.dumps(metadata or {}, ensure_ascii=False)))
            conn.commit()
        return version

    def transition_stage(self, name: str, version: int, stage: str) -> None:
        """stage: staging / production / archived."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE models SET stage = ? WHERE name = ? AND version = ?",
                (stage, name, version),
            )
            conn.commit()

    def list_models(self) -> list[dict]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT name, version, stage, created_at FROM models ORDER BY created_at DESC"
            ).fetchall()
        return [{"name": r[0], "version": r[1], "stage": r[2],
                "created_at": r[3]} for r in rows]

    def get_model(self, name: str, version: int = None, stage: str = None) -> Optional[dict]:
        with sqlite3.connect(self.db_path) as conn:
            if version is not None:
                row = conn.execute(
                    "SELECT metadata_json FROM models WHERE name = ? AND version = ?",
                    (name, version),
                ).fetchone()
            elif stage:
                row = conn.execute("""
                    SELECT metadata_json FROM models
                    WHERE name = ? AND stage = ?
                    ORDER BY version DESC LIMIT 1
                """, (name, stage)).fetchone()
            else:
                row = conn.execute("""
                    SELECT metadata_json FROM models
                    WHERE name = ?
                    ORDER BY version DESC LIMIT 1
                """, (name,)).fetchone()
            if not row:
                return None
            return json.loads(row[0])


# ============================================================
# 实验跟踪 (Run Tracker)
# ============================================================
@dataclass
class Run:
    """单次实验."""
    run_id: str
    experiment: str
    status: str = "running"
    started_at: float = 0.0
    finished_at: float = 0.0
    params: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    tags: dict = field(default_factory=dict)


class ExperimentTracker:
    """实验跟踪 (类似 W&B)."""

    def __init__(self, registry: ModelRegistry):
        self.registry = registry

    def start_run(self, experiment: str, run_name: str = None) -> Run:
        """开始 run."""
        run = Run(
            run_id=run_name or str(uuid.uuid4())[:8],
            experiment=experiment,
            started_at=time.time(),
        )
        return run

    def log_param(self, run: Run, key: str, value: Any) -> None:
        """log param."""
        run.params[key] = value

    def log_metric(self, run: Run, key: str, value: float, step: int = None) -> None:
        """log metric (支持 step, 类似 W&B)."""
        if key not in run.metrics:
            run.metrics[key] = []
        run.metrics[key].append({"value": value, "step": step, "ts": time.time()})

    def set_tag(self, run: Run, key: str, value: str) -> None:
        run.tags[key] = value

    def finish_run(self, run: Run, status: str = "completed") -> None:
        run.status = status
        run.finished_at = time.time()
        with sqlite3.connect(self.registry.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO runs
                (run_id, experiment, status, started_at, finished_at,
                 params_json, metrics_json, tags_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (run.run_id, run.experiment, run.status, run.started_at,
                  run.finished_at, json.dumps(run.params, default=str),
                  json.dumps(run.metrics, default=str),
                  json.dumps(run.tags)))
            conn.commit()

    def list_runs(self, experiment: str = None) -> list[dict]:
        with sqlite3.connect(self.registry.db_path) as conn:
            if experiment:
                rows = conn.execute(
                    "SELECT * FROM runs WHERE experiment = ? ORDER BY started_at DESC",
                    (experiment,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM runs ORDER BY started_at DESC"
                ).fetchall()
        return [{"run_id": r[0], "experiment": r[1], "status": r[2],
                "started_at": r[3], "finished_at": r[4],
                "params": json.loads(r[5] or "{}"),
                "metrics": json.loads(r[6] or "{}"),
                "tags": json.loads(r[7] or "{}")} for r in rows]

    def compare_runs(self, run_ids: list[str]) -> dict:
        """对比多个 run."""
        runs = [r for r in self.list_runs() if r["run_id"] in run_ids]
        # 提取公共 metric keys
        all_metrics = set()
        for r in runs:
            all_metrics.update(r["metrics"].keys())
        comparison = {}
        for mk in all_metrics:
            comparison[mk] = {}
            for r in runs:
                vals = r["metrics"].get(mk, [])
                if isinstance(vals, list) and vals:
                    final = vals[-1].get("value") if isinstance(vals[-1], dict) else vals[-1]
                    comparison[mk][r["run_id"]] = final
                else:
                    comparison[mk][r["run_id"]] = None
        return comparison


# ============================================================
# Checkpoint 管理
# ============================================================
class CheckpointManager:
    """Checkpoint 管理."""

    def __init__(self, registry: ModelRegistry, base_dir: str = None):
        self.registry = registry
        self.base_dir = Path(base_dir) if base_dir else self.registry.store_dir / "checkpoints"
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, run: Run, state: dict, metrics: dict = None,
             metadata: dict = None) -> str:
        """存 checkpoint."""
        ckpt_id = f"{run.run_id}_{int(time.time())}"
        ckpt_path = self.base_dir / f"{ckpt_id}.json"
        ckpt_path.write_text(json.dumps({
            "state": state, "metrics": metrics or {},
            "metadata": metadata or {}, "run_id": run.run_id,
            "ts": time.time(),
        }, default=str, ensure_ascii=False, indent=2), encoding="utf-8")
        # 存 registry
        with sqlite3.connect(self.registry.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO checkpoints
                (checkpoint_id, run_id, path, created_at, metrics_json, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (ckpt_id, run.run_id, str(ckpt_path), time.time(),
                  json.dumps(metrics or {}), json.dumps(metadata or {})))
            conn.commit()
        return str(ckpt_path)

    def load(self, checkpoint_id: str) -> dict:
        """load checkpoint."""
        with sqlite3.connect(self.registry.db_path) as conn:
            row = conn.execute(
                "SELECT path FROM checkpoints WHERE checkpoint_id = ?",
                (checkpoint_id,),
            ).fetchone()
        if not row:
            return {}
        p = Path(row[0])
        if not p.exists():
            return {}
        return json.loads(p.read_text(encoding="utf-8"))


# ============================================================
# 数据集版本管理
# ============================================================
class DatasetRegistry:
    """数据集版本管理 (DVC 简化)."""

    def __init__(self, registry: ModelRegistry):
        self.registry = registry

    def register(self, name: str, version: int, data: Any,
                metadata: dict = None) -> str:
        """注册数据集."""
        # 算 hash
        data_str = json.dumps(data, sort_keys=True, default=str, ensure_ascii=False)
        data_hash = hashlib.sha256(data_str.encode("utf-8")).hexdigest()[:16]
        dataset_id = f"{name}_v{version}"
        # 存 data
        data_path = self.registry.store_dir / f"{dataset_id}.json"
        data_path.write_text(data_str, encoding="utf-8")
        # 存 registry
        with sqlite3.connect(self.registry.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO datasets
                (dataset_id, name, version, hash, path, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (dataset_id, name, version, data_hash, str(data_path),
                  time.time(), json.dumps(metadata or {})))
            conn.commit()
        return dataset_id

    def get(self, dataset_id: str) -> dict:
        """取数据集."""
        with sqlite3.connect(self.registry.db_path) as conn:
            row = conn.execute(
                "SELECT path, hash, metadata_json FROM datasets WHERE dataset_id = ?",
                (dataset_id,),
            ).fetchone()
        if not row:
            return {}
        return {
            "data": json.loads(Path(row[0]).read_text(encoding="utf-8")),
            "hash": row[1],
            "metadata": json.loads(row[2]),
        }


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W78 MLOpsLite 演示")
    print("=" * 60)
    reg = ModelRegistry(store_dir="D:/MG_MGX/outputs/mlops_store")
    reg.db_path.parent.mkdir(parents=True, exist_ok=True)
    # 1. 注册模型
    print("\n[1] 注册 3 个模型版本:")
    v1 = reg.register_model("mg-agent", {"task": "desktop_automation", "params": "1B"})
    v2 = reg.register_model("mg-agent", {"task": "desktop_automation", "params": "7B"})
    v3 = reg.register_model("mg-agent", {"task": "desktop_automation", "params": "13B"})
    print(f"  mg-agent v{v1}, v{v2}, v{v3} (1B / 7B / 13B)")
    reg.transition_stage("mg-agent", v3, "production")
    print(f"  mg-agent v{v3} -> production")
    models = reg.list_models()
    for m in models:
        print(f"  {m['name']} v{m['version']}: {m['stage']}")
    # 2. 实验跟踪
    print("\n[2] 实验跟踪 (3 runs):")
    tracker = ExperimentTracker(reg)
    for exp_i in range(3):
        run = tracker.start_run(experiment="train_agent", run_name=f"run_{exp_i+1}")
        tracker.log_param(run, "lr", 0.001 * (exp_i + 1))
        tracker.log_param(run, "batch_size", 32)
        tracker.log_param(run, "model_size", ["1B", "7B", "13B"][exp_i])
        # 模拟 loss 下降
        for step in range(0, 100, 10):
            loss = 1.0 / (step + 1) + random.random() / 100
            acc = 1 - loss + random.random() / 50
            tracker.log_metric(run, "loss", round(loss, 4), step=step)
            tracker.log_metric(run, "accuracy", round(acc, 4), step=step)
        tracker.set_tag(run, "env", "test")
        tracker.finish_run(run, "completed")
        print(f"  {run.run_id}: lr={run.params['lr']} size={run.params['model_size']}")
    # 3. 对比 runs
    print("\n[3] 对比 runs:")
    cmp = tracker.compare_runs(["run_1", "run_2", "run_3"])
    for metric, vals in cmp.items():
        line = f"  {metric}: "
        for rid, v in vals.items():
            line += f"{rid}={v} "
        print(line)
    # 4. Checkpoint
    print("\n[4] Checkpoint 管理:")
    ckpt_mgr = CheckpointManager(reg)
    run = tracker.list_runs()[0]
    run_obj = Run(**{k: v for k, v in run.items() if k in [
        "run_id", "experiment", "status", "started_at", "finished_at",
        "params", "metrics", "tags"
    ]})
    run_obj.params = run["params"]
    run_obj.metrics = run["metrics"]
    ckpt_path = ckpt_mgr.save(run_obj, state={"weights": [0.1, 0.2, 0.3]},
                              metrics={"final_loss": 0.05},
                              metadata={"epoch": 100})
    print(f"  saved: {ckpt_path}")
    loaded = ckpt_mgr.load(Path(ckpt_path).stem.replace(".json", ""))
    print(f"  loaded state: {loaded.get('state', {})}")
    # 5. 数据集版本
    print("\n[5] 数据集版本管理:")
    ds_reg = DatasetRegistry(reg)
    ds_id = ds_reg.register("mg_dataset", 1, [
        {"text": "MG 项目 W62", "label": "tech"},
        {"text": "mavis 自家 API", "label": "tech"},
    ], metadata={"source": "internal", "n_rows": 2})
    print(f"  dataset: {ds_id}")
    got = ds_reg.get(ds_id)
    print(f"  rows: {len(got['data'])}, hash: {got['hash']}")
    # 6. 总结
    print("\n[6] Summary:")
    print(f"  models: {len(reg.list_models())}")
    print(f"  runs: {len(tracker.list_runs())}")
    print()
    print("=" * 60)
    print("Summary: MLOpsLite")
    print("  - 模型注册表 (类似 MLflow)")
    print("  - 实验跟踪 (params + metrics + tags)")
    print("  - run 对比 (compare)")
    print("  - Checkpoint 管理 (save/load)")
    print("  - 数据集版本 (DVC 简化)")
    print("=" * 60)


if __name__ == "__main__":
    import random
    demo()
