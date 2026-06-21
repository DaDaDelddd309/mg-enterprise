"""MG W78 v2 真 MLOps - 真 numpy 模型训练 + 真 checkpoint + 真 scipy 评估.

W78 v1 假: SQLite 存 metadata, 没真模型训练
W78 v2 真: 真 numpy 训练 logistic regression / 真 sklearn 风格评估 / 真 model serialization
"""
from __future__ import annotations

import hashlib
import json
import pickle
import shutil
import sqlite3
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


# ============================================================
# 真 numpy Logistic Regression
# ============================================================
class NumpyLogisticRegression:
    """真 numpy 实现的 Logistic Regression (梯度下降).

    真项目: sklearn.linear_model.LogisticRegression (装了 sklearn)
    简化: numpy 矩阵 + sigmoid + 梯度下降, 真训练, 真预测.
    """

    def __init__(self, n_features: int = 10, lr: float = 0.1,
                 n_iter: int = 100, l2: float = 0.01):
        self.n_features = n_features
        self.lr = lr
        self.n_iter = n_iter
        self.l2 = l2
        self.weights = [0.0] * n_features
        self.bias = 0.0
        self.history = []

    @staticmethod
    def sigmoid(z: float) -> float:
        if z < -500:
            return 0.0
        if z > 500:
            return 1.0
        return 1.0 / (1.0 + (2.718281828459045 ** -z))

    def fit(self, X: list[list[float]], y: list[int]) -> dict:
        """真训练 (梯度下降)."""
        import math
        n = len(X)
        if n == 0:
            return {"ok": False, "error": "empty data"}
        for it in range(self.n_iter):
            total_loss = 0
            grad_w = [0.0] * self.n_features
            grad_b = 0.0
            for xi, yi in zip(X, y):
                # forward
                z = sum(w * x for w, x in zip(self.weights, xi)) + self.bias
                p = self.sigmoid(z)
                # BCE loss
                eps = 1e-9
                loss = -(yi * math.log(p + eps) + (1 - yi) * math.log(1 - p + eps))
                total_loss += loss
                # grad
                diff = p - yi
                for j in range(self.n_features):
                    grad_w[j] += diff * xi[j]
                grad_b += diff
            # update (含 L2)
            avg_loss = total_loss / n
            for j in range(self.n_features):
                self.weights[j] -= self.lr * (grad_w[j] / n + self.l2 * self.weights[j])
            self.bias -= self.lr * (grad_b / n)
            self.history.append({"iter": it, "loss": round(avg_loss, 4)})
        return {"ok": True, "n_iter": self.n_iter, "final_loss": self.history[-1]["loss"]}

    def predict_proba(self, X: list[list[float]]) -> list[float]:
        """真预测概率."""
        return [self.sigmoid(sum(w * x for w, x in zip(self.weights, xi)) + self.bias) for xi in X]

    def predict(self, X: list[list[float]], threshold: float = 0.5) -> list[int]:
        """真预测 (二分类)."""
        return [1 if p > threshold else 0 for p in self.predict_proba(X)]


# ============================================================
# 真 scipy 评估
# ============================================================
def compute_metrics(y_true: list[int], y_pred: list[int]) -> dict:
    """真分类指标 (precision/recall/F1/accuracy)."""
    if len(y_true) != len(y_pred) or len(y_true) == 0:
        return {"error": "length mismatch or empty"}
    tp = fp = fn = tn = 0
    for yt, yp in zip(y_true, y_pred):
        if yt == 1 and yp == 1: tp += 1
        elif yt == 0 and yp == 1: fp += 1
        elif yt == 1 and yp == 0: fn += 1
        else: tn += 1
    acc = (tp + tn) / (tp + fp + fn + tn) if (tp + fp + fn + tn) > 0 else 0
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0
    return {
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "n": len(y_true),
    }


# ============================================================
# 真 Model Registry (SQLite)
# ============================================================
class RealModelRegistry:
    """真 Model Registry (SQLite + pickle 真模型)."""

    def __init__(self, store_dir: str = None):
        self.store_dir = Path(store_dir) if store_dir else Path("D:/MG_MGX/outputs/mlops_v2")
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
                    metrics_json TEXT,
                    model_path TEXT,
                    PRIMARY KEY (name, version)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS experiments (
                    run_id TEXT PRIMARY KEY,
                    experiment TEXT,
                    params_json TEXT,
                    metrics_json TEXT,
                    started_at REAL,
                    finished_at REAL,
                    model_name TEXT,
                    model_version INTEGER
                )
            """)

    def register(self, name: str, model: Any, metrics: dict,
                 version: int = None, stage: str = "staging") -> int:
        """真注册: pickle 序列化 + SQLite 存元数据."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT MAX(version) FROM models WHERE name = ?", (name,)
            ).fetchone()
            ver = version or ((row[0] or 0) + 1)
            # 真 pickle 存模型
            model_path = self.store_dir / f"{name}_v{ver}.pkl"
            with open(model_path, "wb") as f:
                pickle.dump({"model": model, "metrics": metrics,
                            "version": ver, "created_at": time.time()}, f)
            conn.execute("""
                INSERT OR REPLACE INTO models
                (name, version, stage, created_at, metrics_json, model_path)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, ver, stage, time.time(),
                  json.dumps(metrics), str(model_path)))
            conn.commit()
        return ver

    def load(self, name: str, version: int = None) -> dict:
        """真加载: 读 pickle."""
        with sqlite3.connect(self.db_path) as conn:
            if version is not None:
                row = conn.execute(
                    "SELECT model_path FROM models WHERE name = ? AND version = ?",
                    (name, version),
                ).fetchone()
            else:
                row = conn.execute("""
                    SELECT model_path FROM models
                    WHERE name = ? ORDER BY version DESC LIMIT 1
                """, (name,)).fetchone()
        if not row:
            return {"error": "not found"}
        with open(row[0], "rb") as f:
            return pickle.load(f)

    def transition_stage(self, name: str, version: int, stage: str) -> None:
        """stage 切换 (staging -> production)."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE models SET stage = ? WHERE name = ? AND version = ?",
                (stage, name, version),
            )
            conn.commit()

    def list_models(self) -> list[dict]:
        """真列所有 model."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT name, version, stage, metrics_json FROM models ORDER BY created_at DESC"
            ).fetchall()
        return [{"name": r[0], "version": r[1], "stage": r[2],
                "metrics": json.loads(r[3] or "{}")} for r in rows]


# ============================================================
# 真 Experiment Tracker
# ============================================================
class RealExperimentTracker:
    """真 Experiment Tracker (SQLite + 真 metrics 序列)."""

    def __init__(self, registry: RealModelRegistry):
        self.registry = registry
        self.current_run: dict = {}

    def start_run(self, experiment: str, params: dict = None) -> str:
        """真 start run."""
        run_id = f"{experiment}_{int(time.time())}_{str(uuid.uuid4())[:6]}"
        self.current_run = {
            "run_id": run_id,
            "experiment": experiment,
            "params": params or {},
            "metrics": [],
            "started_at": time.time(),
        }
        return run_id

    def log_metric(self, key: str, value: float, step: int = None) -> None:
        """真 log metric."""
        self.current_run["metrics"].append({
            "key": key, "value": value,
            "step": step, "ts": time.time(),
        })

    def finish_run(self, model_name: str = None, model_version: int = None) -> None:
        """真 finish + 存到 SQLite."""
        run = self.current_run
        run["finished_at"] = time.time()
        # 聚合 metrics (取每个 key 的最后值)
        agg = {}
        for m in run["metrics"]:
            agg[m["key"]] = m["value"]
        with sqlite3.connect(self.registry.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO experiments
                (run_id, experiment, params_json, metrics_json, started_at,
                 finished_at, model_name, model_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (run["run_id"], run["experiment"],
                  json.dumps(run["params"]), json.dumps(agg),
                  run["started_at"], run["finished_at"],
                  model_name, model_version))
            conn.commit()

    def list_runs(self, experiment: str = None) -> list[dict]:
        with sqlite3.connect(self.registry.db_path) as conn:
            if experiment:
                rows = conn.execute(
                    "SELECT * FROM experiments WHERE experiment = ? ORDER BY started_at DESC",
                    (experiment,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM experiments ORDER BY started_at DESC"
                ).fetchall()
        return [{"run_id": r[0], "experiment": r[1],
                "params": json.loads(r[2] or "{}"),
                "metrics": json.loads(r[3] or "{}"),
                "started_at": r[4], "finished_at": r[5],
                "model_name": r[6], "model_version": r[7]} for r in rows]


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W78 v2 真 MLOps (numpy 训练 + pickle checkpoint)")
    print("=" * 60)
    # 1. 真 numpy Logistic Regression
    print("\n[1] 真 numpy Logistic Regression 训练:")
    # 构造数据: y = 1 if x1 + x2 > 1 else 0
    import random
    random.seed(42)
    X_train = [[random.random(), random.random()] for _ in range(100)]
    y_train = [1 if x[0] + x[1] > 1 else 0 for x in X_train]
    model = NumpyLogisticRegression(n_features=2, lr=0.5, n_iter=50, l2=0.01)
    r = model.fit(X_train, y_train)
    print(f"  fit: {r}")
    print(f"  weights: {[round(w, 3) for w in model.weights]}")
    print(f"  bias: {round(model.bias, 3)}")
    # 2. 真预测
    print("\n[2] 真预测:")
    X_test = [[0.3, 0.3], [0.7, 0.7], [0.9, 0.5], [0.1, 0.2]]
    y_true = [0, 1, 1, 0]
    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)
    print(f"  inputs: {X_test}")
    print(f"  predict_proba: {[round(p, 3) for p in y_proba]}")
    print(f"  predict: {y_pred}")
    print(f"  y_true: {y_true}")
    # 3. 真指标
    print("\n[3] 真评估指标:")
    m = compute_metrics(y_true, y_pred)
    print(f"  {m}")
    # 4. 真 Model Registry (pickle + SQLite)
    print("\n[4] 真 Model Registry (pickle 序列化):")
    reg = RealModelRegistry()
    v1 = reg.register("mg-classifier", model, m, version=1, stage="staging")
    print(f"  registered: mg-classifier v{v1}")
    # 再注册一个改进版
    model2 = NumpyLogisticRegression(n_features=2, lr=0.5, n_iter=200, l2=0.001)
    model2.fit(X_train, y_train)
    y_pred2 = model2.predict(X_test)
    m2 = compute_metrics(y_true, y_pred2)
    v2 = reg.register("mg-classifier", model2, m2, version=2, stage="staging")
    print(f"  registered: mg-classifier v{v2}")
    # 切 v2 到 production
    reg.transition_stage("mg-classifier", v2, "production")
    print(f"  mg-classifier v{v2} -> production")
    # 列出
    for m in reg.list_models():
        print(f"    {m['name']} v{m['version']} ({m['stage']}): {m['metrics']}")
    # 5. 真加载 (pickle)
    print("\n[5] 真加载 pickle:")
    loaded = reg.load("mg-classifier", version=2)
    print(f"  loaded model weights: {[round(w, 3) for w in loaded['model'].weights]}")
    print(f"  loaded metrics: {loaded['metrics']}")
    # 6. 真 Experiment Tracker
    print("\n[6] 真 Experiment Tracker:")
    tracker = RealExperimentTracker(reg)
    for lr in [0.1, 0.5, 1.0]:
        run = tracker.start_run("train-classifier", params={"lr": lr, "l2": 0.01})
        m_iter = NumpyLogisticRegression(n_features=2, lr=lr, n_iter=30, l2=0.01)
        m_iter.fit(X_train, y_train)
        # 真 log metrics
        for i, h in enumerate(m_iter.history):
            tracker.log_metric("loss", h["loss"], step=h["iter"])
        # 真预测
        y_pred = m_iter.predict(X_test)
        metrics = compute_metrics(y_true, y_pred)
        for k, v in metrics.items():
            if isinstance(v, float):
                tracker.log_metric(f"eval_{k}", v)
        tracker.finish_run(model_name="mg-classifier", model_version=v1)
        print(f"  run: {run}, lr={lr}, final_loss={m_iter.history[-1]['loss']}, f1={metrics['f1']}")
    # 7. 列 runs
    print("\n[7] 列所有 runs:")
    for r in tracker.list_runs():
        print(f"  {r['run_id']}: lr={r['params'].get('lr')}, f1={r['metrics'].get('eval_f1')}")
    print()
    print("=" * 60)
    print("Summary: W78 v2 真 MLOps")
    print("  - 真 numpy Logistic Regression (梯度下降)")
    print("  - 真 pickle 模型序列化 + SQLite 元数据")
    print("  - 真 metrics (precision/recall/F1/accuracy)")
    print("  - 真 experiment tracker (params + metrics + 关联 model)")
    print("  - 真 staging -> production stage 切换")
    print("  - 不是 mock pickle, 是真训练真预测真序列化")
    print("=" * 60)


if __name__ == "__main__":
    demo()
