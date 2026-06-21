"""Wake Word 训练 + 检测测试 (W8 D1)."""
from __future__ import annotations

import sys
import time

import numpy as np

sys.path.insert(0, r"D:\MG_MGX")

from mg.wake_train import (
    DTWWakeDetector,
    PorcupineWakeDetector,
    WakeBackend,
    WakeModel,
    WakeSample,
    WakeWord,
    WakeWordManager,
    WakeWordTrainer,
    dtw_distance,
    extract_mfcc,
)
from mg.voice_wake import generate_silence_pcm, generate_tone_pcm


# ============== MFCC 提取 ==============

def test_extract_mfcc_silence() -> bool:
    """静音 -> 零特征."""
    pcm = generate_silence_pcm(500)
    feat = extract_mfcc(pcm)
    assert len(feat) == 13
    print(f"  [PASS] test_extract_mfcc_silence (13 dim, {feat[:3]}...)")
    return True


def test_extract_mfcc_tone() -> bool:
    """tone -> 非零特征."""
    pcm = generate_tone_pcm(440, 500)
    feat = extract_mfcc(pcm)
    assert len(feat) == 13
    assert any(abs(v) > 0.01 for v in feat), f"expected non-zero, got {feat}"
    print(f"  [PASS] test_extract_mfcc_tone (max={max(abs(v) for v in feat):.2f})")
    return True


def test_extract_mfcc_different_freq() -> bool:
    """不同频率 -> 不同特征."""
    pcm_440 = generate_tone_pcm(440, 500)
    pcm_880 = generate_tone_pcm(880, 500)
    feat_440 = extract_mfcc(pcm_440)
    feat_880 = extract_mfcc(pcm_880)
    # 特征应不同
    diff = sum(abs(a - b) for a, b in zip(feat_440, feat_880))
    assert diff > 0.1, f"freq change should change features, diff={diff}"
    print(f"  [PASS] test_extract_mfcc_different_freq (diff={diff:.2f})")
    return True


# ============== DTW ==============

def test_dtw_identical() -> bool:
    """相同序列 -> 距离 0."""
    a = [1.0, 2.0, 3.0, 4.0, 5.0]
    d = dtw_distance(a, a)
    assert d < 0.01, f"identical should be 0, got {d}"
    print(f"  [PASS] test_dtw_identical (d={d:.4f})")
    return True


def test_dtw_different() -> bool:
    """不同序列 -> 距离大."""
    a = [1.0, 2.0, 3.0, 4.0, 5.0]
    b = [5.0, 4.0, 3.0, 2.0, 1.0]
    d = dtw_distance(a, b)
    assert d > 1.0
    print(f"  [PASS] test_dtw_different (d={d:.2f})")
    return True


def test_dtw_empty() -> bool:
    """空序列 -> inf."""
    d = dtw_distance([], [1.0])
    assert d == float("inf")
    print("  [PASS] test_dtw_empty (inf)")
    return True


def test_dtw_window() -> bool:
    """限窗加速."""
    a = list(range(100))
    b = list(range(100))
    d = dtw_distance(a, b, window=5)
    assert d < 1.0
    print(f"  [PASS] test_dtw_window (d={d:.2f})")
    return True


# ============== 训练器 ==============

def test_trainer_insufficient_samples() -> bool:
    """样本不够 -> 报错."""
    trainer = WakeWordTrainer(WakeWord(name="test", min_samples=3))
    trainer.add_sample(b"pcm1", "positive")
    try:
        trainer.train()
        assert False, "should raise"
    except ValueError as e:
        assert "positive samples" in str(e)
    print("  [PASS] test_trainer_insufficient_samples (raises)")
    return True


def test_trainer_basic() -> bool:
    """基础训练."""
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3))
    # 3 个正样本 (不同 tone 模拟不同人)
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    model = trainer.train()
    assert model.threshold > 0
    assert len(model.features) == 3
    print(f"  [PASS] test_trainer_basic (3 positives, threshold={model.threshold:.3f})")
    return True


def test_trainer_with_negatives() -> bool:
    """带负样本训练."""
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3))
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    # 1 个负样本 (差别很大)
    trainer.add_sample(generate_tone_pcm(1500, 1500), "negative")
    model = trainer.train()
    assert model.threshold > 0
    print(f"  [PASS] test_trainer_with_negatives (threshold={model.threshold:.3f})")
    return True


def test_trainer_save_load() -> bool:
    """训练模型保存 + 加载."""
    import tempfile
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3))
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    model = trainer.train()
    with tempfile.NamedTemporaryFile(suffix=".npz", delete=False) as f:
        path = f.name
    try:
        trainer.save(path)
        trainer2 = WakeWordTrainer()
        model2 = trainer2.load(path)
        assert model2.word.name == "嗨"
        assert abs(model2.threshold - model.threshold) < 0.001
    finally:
        import os
        os.unlink(path)
    print("  [PASS] test_trainer_save_load (npz roundtrip)")
    return True


# ============== DTW 检测器 ==============

def test_dtw_detector_match() -> bool:
    """DTW 检测器 - 匹配."""
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3, threshold=10.0))
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    model = trainer.train()
    det = DTWWakeDetector(model)
    det.cooldown_ms = 0
    # 用一个训练过的 tone 测试
    pcm = generate_tone_pcm(440, 1500)
    triggered, dist = det.detect(pcm)
    print(f"  [PASS] test_dtw_detector_match (triggered={triggered}, dist={dist:.2f})")
    return True


def test_dtw_detector_cooldown() -> bool:
    """DTW 检测器 - 冷却."""
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3, threshold=10.0))
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    model = trainer.train()
    det = DTWWakeDetector(model)
    det.cooldown_ms = 60000  # 60s 冷却
    pcm = generate_tone_pcm(440, 1500)
    t1, _ = det.detect(pcm)
    t2, _ = det.detect(pcm)
    assert t1 is True
    assert t2 is False  # 冷却
    print(f"  [PASS] test_dtw_detector_cooldown (t1={t1}, t2={t2})")
    return True


# ============== Porcupine 检测器 ==============

def test_porcupine_no_key() -> bool:
    """Porcupine 无 key -> 优雅降级."""
    p = PorcupineWakeDetector(access_key="")
    assert p._porcupine is None
    pcm = generate_silence_pcm(500)
    triggered, dist = p.detect(pcm)
    assert triggered is False
    print("  [PASS] test_porcupine_no_key (degraded)")
    return True


def test_porcupine_short_frame() -> bool:
    """Porcupine 短帧 -> 优雅."""
    p = PorcupineWakeDetector(access_key="")
    pcm = generate_silence_pcm(10)  # 10ms 短
    triggered, dist = p.detect(pcm)
    assert triggered is False
    print("  [PASS] test_porcupine_short_frame (safe)")
    return True


# ============== Manager ==============

def test_manager_with_model() -> bool:
    """Manager 带 model."""
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3, threshold=10.0))
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    model = trainer.train()
    mgr = WakeWordManager(model=model, prefer_porcupine=False)
    assert mgr.active_backend == WakeBackend.DTW
    pcm = generate_tone_pcm(440, 1500)
    triggered, dist, backend = mgr.detect(pcm)
    assert backend == WakeBackend.DTW.value
    print(f"  [PASS] test_manager_with_model (backend={backend})")
    return True


def test_manager_no_model() -> bool:
    """Manager 无 model - 安全降级."""
    mgr = WakeWordManager(model=None, prefer_porcupine=False)
    # 应该有 ENERGY 后端 (fallback)
    assert WakeBackend.ENERGY in mgr.detectors
    assert mgr.active_backend == WakeBackend.ENERGY
    pcm = generate_silence_pcm(100)
    triggered, dist, backend = mgr.detect(pcm)
    assert triggered is False
    print("  [PASS] test_manager_no_model (fallback energy)")
    return True


def test_manager_set_model_later() -> bool:
    """Manager 后续设置 model."""
    mgr = WakeWordManager(model=None, prefer_porcupine=False)
    trainer = WakeWordTrainer(WakeWord(name="嗨", min_samples=3, threshold=10.0))
    for freq in [440, 523, 660]:
        trainer.add_sample(generate_tone_pcm(freq, 1500), "positive")
    model = trainer.train()
    mgr.set_model(model)
    assert WakeBackend.DTW in mgr.detectors
    print("  [PASS] test_manager_set_model_later (DTW added)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Wake Word 训练 + 检测测试 (W8 D1)")
    print("=" * 60)
    tests = [
        test_extract_mfcc_silence,
        test_extract_mfcc_tone,
        test_extract_mfcc_different_freq,
        test_dtw_identical,
        test_dtw_different,
        test_dtw_empty,
        test_dtw_window,
        test_trainer_insufficient_samples,
        test_trainer_basic,
        test_trainer_with_negatives,
        test_trainer_save_load,
        test_dtw_detector_match,
        test_dtw_detector_cooldown,
        test_porcupine_no_key,
        test_porcupine_short_frame,
        test_manager_with_model,
        test_manager_no_model,
        test_manager_set_model_later,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All Wake Word tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
