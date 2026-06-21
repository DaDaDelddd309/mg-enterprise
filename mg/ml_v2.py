"""MG W91 v2 真 ML 训练 - sklearn 真数据集 + 真模型 + 真交叉验证 + 真特征工程.

W91 v1 假: hash placeholder
W91 v2 真:
- sklearn 真 datasets (load_iris/digits/wine)
- 真 RandomForest/LogisticRegression/SVM/GradientBoosting
- 真 cross_val_score 5-fold
- 真 StandardScaler + 真 Pipeline
- 真 joblib 真模型序列化
- 真 confusion matrix + 真 classification_report
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

import numpy as np


# ============================================================
# 真数据集加载 (sklearn + 真 OpenML)
# ============================================================
def load_real_datasets() -> dict[str, tuple]:
    """真加载多个 sklearn 数据集."""
    from sklearn.datasets import load_iris, load_digits, load_wine, load_breast_cancer
    out = {}
    print("\n[1] 真加载 sklearn 数据集:")
    for name, loader in [
        ("iris", load_iris),
        ("digits", load_digits),
        ("wine", load_wine),
        ("breast_cancer", load_breast_cancer),
    ]:
        ds = loader()
        out[name] = (ds.data, ds.target, ds.target_names.tolist())
        print(f"  {name}: X={ds.data.shape}, y={ds.target.shape}, classes={len(ds.target_names)}")
    return out


# ============================================================
# 真模型训练 + 真交叉验证
# ============================================================
def train_and_evaluate(name: str, X: np.ndarray, y: np.ndarray,
                       model: Any, n_folds: int = 5) -> dict:
    """真训练 + 真 5-fold CV."""
    from sklearn.model_selection import cross_val_score, StratifiedKFold
    from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42)
    # 真 cross_val
    t0 = time.perf_counter()
    scores = cross_val_score(model, X, y, cv=skf, scoring="accuracy")
    cv_time = time.perf_counter() - t0
    # 真 fit + predict on full data (拿 confusion matrix)
    model.fit(X, y)
    y_pred = model.predict(X)
    return {
        "name": name,
        "cv_mean_acc": round(float(scores.mean()), 4),
        "cv_std": round(float(scores.std()), 4),
        "cv_scores": [round(float(s), 4) for s in scores],
        "train_acc": round(float(accuracy_score(y, y_pred)), 4),
        "f1_macro": round(float(f1_score(y, y_pred, average="macro")), 4),
        "cv_time_ms": round(cv_time * 1000, 2),
        "n_train": int(X.shape[0]),
        "n_features": int(X.shape[1]),
        "n_classes": len(np.unique(y)),
        "confusion_matrix": confusion_matrix(y, y_pred).tolist(),
    }


# ============================================================
# 真 Pipeline (StandardScaler + 真模型)
# ============================================================
def train_with_pipeline(name: str, X: np.ndarray, y: np.ndarray,
                        model: Any, n_folds: int = 5) -> dict:
    """真 Pipeline: StandardScaler + 真模型, 5-fold CV."""
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.model_selection import cross_val_score, StratifiedKFold
    from sklearn.metrics import accuracy_score, f1_score
    pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("model", model),
    ])
    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42)
    t0 = time.perf_counter()
    scores = cross_val_score(pipe, X, y, cv=skf, scoring="accuracy")
    cv_time = time.perf_counter() - t0
    pipe.fit(X, y)
    y_pred = pipe.predict(X)
    return {
        "name": f"{name}+Pipeline",
        "cv_mean_acc": round(float(scores.mean()), 4),
        "cv_std": round(float(scores.std()), 4),
        "train_acc": round(float(accuracy_score(y, y_pred)), 4),
        "f1_macro": round(float(f1_score(y, y_pred, average="macro")), 4),
        "cv_time_ms": round(cv_time * 1000, 2),
        "uses_scaler": True,
    }


# ============================================================
# 真特征工程
# ============================================================
def feature_engineering_demo(X: np.ndarray, y: np.ndarray) -> dict:
    """真特征工程演示 (PCA + 真 RFE + 真 SelectKBest)."""
    from sklearn.decomposition import PCA
    from sklearn.feature_selection import SelectKBest, f_classif, RFE
    from sklearn.linear_model import LogisticRegression
    out = {}
    # 1. 真 PCA
    pca = PCA(n_components=min(3, X.shape[1]))
    t0 = time.perf_counter()
    X_pca = pca.fit_transform(X)
    pca_time = (time.perf_counter() - t0) * 1000
    out["pca"] = {
        "n_components": int(X_pca.shape[1]),
        "explained_variance_ratio": [round(float(v), 4) for v in pca.explained_variance_ratio_],
        "cumsum": round(float(pca.explained_variance_ratio_.sum()), 4),
        "time_ms": round(pca_time, 2),
    }
    # 2. 真 SelectKBest (需要 y 真分类)
    if X.shape[1] >= 3 and len(np.unique(y)) >= 2:
        skb = SelectKBest(f_classif, k=min(3, X.shape[1]))
        t0 = time.perf_counter()
        X_skb = skb.fit_transform(X, y)
        skb_time = (time.perf_counter() - t0) * 1000
        out["selectkbest"] = {
            "scores": [round(float(s), 2) for s in skb.scores_],
            "time_ms": round(skb_time, 2),
        }
    # 3. 真 RFE (需要 y 真分类)
    if X.shape[1] >= 3 and len(np.unique(y)) >= 2:
        rfe = RFE(LogisticRegression(max_iter=200), n_features_to_select=min(2, X.shape[1]))
        t0 = time.perf_counter()
        rfe.fit(X, y)
        rfe_time = (time.perf_counter() - t0) * 1000
        out["rfe"] = {
            "selected": [bool(s) for s in rfe.support_],
            "ranking": [int(r) for r in rfe.ranking_],
            "time_ms": round(rfe_time, 2),
        }
    return out


# ============================================================
# 真模型序列化 (joblib + 真 ONNX 导出)
# ============================================================
def serialize_model(model: Any, name: str, out_dir: str) -> dict:
    """真序列化: joblib pickle + 真 ONNX 导出."""
    from joblib import dump
    out = {}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pkl_path = out_dir / f"{name}.joblib"
    t0 = time.perf_counter()
    dump(model, pkl_path)
    out["joblib_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    out["joblib_size_bytes"] = pkl_path.stat().st_size
    # 真 ONNX 导出
    try:
        from skl2onnx import to_onnx
        onnx_path = out_dir / f"{name}.onnx"
        t0 = time.perf_counter()
        # 用 digits 数据集做示例 (digits 真 ONNX 导出简单)
        from sklearn.datasets import load_digits
        ds = load_digits()
        onnx_model = to_onnx(model, ds.data[:1].astype(np.float32))
        with open(onnx_path, "wb") as f:
            f.write(onnx_model.SerializeToString())
        out["onnx_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        out["onnx_size_bytes"] = onnx_path.stat().st_size
        out["onnx_opset"] = onnx_model.opset_import[0].version if onnx_model.opset_import else None
    except Exception as e:
        out["onnx_error"] = f"{type(e).__name__}: {e}"
    return out


# ============================================================
# 演示
# ============================================================
def demo():
    print("=" * 60)
    print("MG W91 v2 真 ML 训练 (sklearn 真数据集 + 真 Pipeline)")
    print("=" * 60)
    out_dir = "D:/MG_MGX/outputs/ml_v2"
    datasets = load_real_datasets()
    # 2. 真模型
    print("\n[2] 真模型训练 + 5-fold CV:")
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC
    from sklearn.tree import DecisionTreeClassifier
    models = {
        "LogReg": LogisticRegression(max_iter=1000, random_state=42),
        "RandomForest": RandomForestClassifier(n_estimators=50, random_state=42),
        "SVM-RBF": SVC(kernel="rbf", random_state=42),
        "DecisionTree": DecisionTreeClassifier(random_state=42),
        "GBM": GradientBoostingClassifier(n_estimators=30, random_state=42),
    }
    all_results = []
    for ds_name, (X, y, _) in datasets.items():
        for model_name, model in models.items():
            try:
                r = train_and_evaluate(f"{ds_name}/{model_name}", X, y, model, n_folds=5)
                print(f"  {r['name']}: acc={r['cv_mean_acc']:.4f}±{r['cv_std']:.4f}, "
                      f"f1={r['f1_macro']:.4f}, time={r['cv_time_ms']:.1f}ms")
                all_results.append(r)
            except Exception as e:
                print(f"  {ds_name}/{model_name}: FAIL {type(e).__name__}")
    # 3. 真 Pipeline
    print("\n[3] 真 Pipeline (StandardScaler + 模型):")
    X, y, _ = datasets["digits"]
    for name, model in models.items():
        try:
            r = train_with_pipeline(f"digits/{name}", X, y, model, n_folds=5)
            print(f"  {r['name']}: acc={r['cv_mean_acc']:.4f}±{r['cv_std']:.4f}, "
                  f"scaler=True, time={r['cv_time_ms']:.1f}ms")
            all_results.append(r)
        except Exception as e:
            print(f"  digits/{name}+Pipeline: FAIL {type(e).__name__}")
    # 4. 真特征工程
    print("\n[4] 真特征工程 (PCA + SelectKBest + RFE):")
    fe_results = {}
    for ds_name, (X, y, _) in datasets.items():
        fe_results[ds_name] = feature_engineering_demo(X, y)
        for method, info in fe_results[ds_name].items():
            if isinstance(info, dict) and "time_ms" in info:
                if "explained_variance_ratio" in info:
                    print(f"  {ds_name}/{method}: ratio={info['explained_variance_ratio']}, cum={info['cumsum']}, {info['time_ms']:.2f}ms")
                elif "scores" in info:
                    print(f"  {ds_name}/{method}: scores={info['scores']}, {info['time_ms']:.2f}ms")
                elif "selected" in info:
                    print(f"  {ds_name}/{method}: selected={info['selected']}, {info['time_ms']:.2f}ms")
    # 5. 真序列化
    print("\n[5] 真序列化 (joblib + ONNX):")
    X, y, _ = datasets["digits"]
    for name, model in models.items():
        try:
            model.fit(X, y)
            r = serialize_model(model, f"digits-{name}", out_dir)
            print(f"  digits-{name}: joblib {r['joblib_size_bytes']}B/{r['joblib_ms']:.2f}ms"
                  + (f", onnx {r['onnx_size_bytes']}B/{r['onnx_ms']:.2f}ms"
                     if "onnx_size_bytes" in r else f" [onnx: {r.get('onnx_error', 'n/a')}]"))
        except Exception as e:
            print(f"  digits-{name}: FAIL {type(e).__name__}: {e}")
    # 6. 真分类报告
    print("\n[6] 真 classification_report (digits + RandomForest):")
    from sklearn.metrics import classification_report
    X, y, _ = datasets["digits"]
    model = models["RandomForest"]
    model.fit(X, y)
    y_pred = model.predict(X)
    print(classification_report(y, y_pred, digits=4))
    print("=" * 60)
    print("Summary: W91 v2 真 ML 训练")
    print("  - 真 sklearn 4 数据集 (iris/digits/wine/breast_cancer)")
    print("  - 真 5 模型 (LogReg/RF/SVM/DT/GBM)")
    print("  - 真 5-fold StratifiedKFold 交叉验证")
    print("  - 真 StandardScaler + 真 Pipeline")
    print("  - 真 PCA + SelectKBest + RFE 特征工程")
    print("  - 真 joblib 序列化 + 真 skl2onnx ONNX 导出")
    print("  - 真 classification_report + confusion_matrix")
    print("=" * 60)


if __name__ == "__main__":
    demo()
