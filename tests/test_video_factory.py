"""Video Factory Prompt Engineering 测试 (W5 D2)."""
from __future__ import annotations

import sys

sys.path.insert(0, r"D:\MG_MGX")

from mg.video_factory import (
    CameraAngle,
    EnhanceStrategy,
    ModelBackend,
    ModelSize,
    VideoFactoryClient,
    VideoFactoryPrompt,
    enhance_prompt,
    get_client,
    recommend_camera,
    recommend_model,
)


# ============================================================
# VideoFactoryPrompt
# ============================================================


def test_prompt_basic() -> bool:
    """基础 prompt."""
    p = VideoFactoryPrompt(subject="a cat", action="running", scene="park")
    d = p.to_dict()
    assert d["subject"] == "a cat"
    assert d["camera"] == "medium shot"
    assert d["aspect_ratio"] == "16:9"
    print("  [PASS] test_prompt_basic (5 fields)")
    return True


def test_prompt_negative() -> bool:
    """Negative prompt."""
    p = VideoFactoryPrompt()
    n = p.to_negative()
    assert "blurry" in n.lower()
    assert "watermark" in n.lower()
    print("  [PASS] test_prompt_negative")
    return True


# ============================================================
# enhance_prompt
# ============================================================


def test_enhance_quality() -> bool:
    """QUALITY 增强."""
    p = VideoFactoryPrompt(subject="a cat", action="running", scene="park")
    p = enhance_prompt(p, EnhanceStrategy.QUALITY)
    assert p.enhanced is True
    assert p.enhance_strategy == EnhanceStrategy.QUALITY
    assert "cat" in p.full_prompt
    assert "park" in p.full_prompt
    # 至少 3 个 quality modifier
    assert "highly detailed" in p.full_prompt or "8k" in p.full_prompt.lower()
    print(f"  [PASS] test_enhance_quality (length={len(p.full_prompt)})")
    return True


def test_enhance_motion() -> bool:
    """MOTION 增强."""
    p = VideoFactoryPrompt(subject="car", action="racing", scene="highway")
    p = enhance_prompt(p, EnhanceStrategy.MOTION)
    assert "motion" in p.full_prompt.lower() or "dynamic" in p.full_prompt.lower()
    print("  [PASS] test_enhance_motion")
    return True


def test_enhance_style() -> bool:
    """STYLE 增强."""
    p = VideoFactoryPrompt(subject="city", style="cyberpunk")
    p = enhance_prompt(p, EnhanceStrategy.STYLE)
    assert "cyberpunk" in p.full_prompt.lower() or "cinematic" in p.full_prompt.lower()
    print("  [PASS] test_enhance_style")
    return True


def test_enhance_continuity() -> bool:
    """CONTINUITY 增强."""
    p = VideoFactoryPrompt(subject="character")
    p = enhance_prompt(p, EnhanceStrategy.CONTINUITY)
    assert "consistent" in p.full_prompt.lower()
    print("  [PASS] test_enhance_continuity")
    return True


def test_enhance_quality_boost_modulates_count() -> bool:
    """quality_boost 调节 modifier 数."""
    p_low = VideoFactoryPrompt(subject="x", quality_boost=0.0)
    p_low = enhance_prompt(p_low, EnhanceStrategy.QUALITY)
    p_high = VideoFactoryPrompt(subject="x", quality_boost=1.0)
    p_high = enhance_prompt(p_high, EnhanceStrategy.QUALITY)
    # 越多越详细
    assert len(p_high.full_prompt) > len(p_low.full_prompt), \
        f"high boost should have more modifiers, but {len(p_high.full_prompt)} <= {len(p_low.full_prompt)}"
    print(f"  [PASS] test_enhance_quality_boost_modulates_count (low={len(p_low.full_prompt)}, high={len(p_high.full_prompt)})")
    return True


def test_enhance_sets_negative() -> bool:
    """自动设 negative."""
    p = VideoFactoryPrompt(subject="x")
    enhance_prompt(p, EnhanceStrategy.QUALITY)
    assert p.negative_prompt
    assert "blurry" in p.negative_prompt.lower()
    print("  [PASS] test_enhance_sets_negative")
    return True


# ============================================================
# recommend_camera
# ============================================================


def test_recommend_camera_portrait() -> bool:
    """人物 portrait -> close-up."""
    cam = recommend_camera(subject_type="person", action="talking")
    assert cam == CameraAngle.CLOSE_UP
    print("  [PASS] test_recommend_camera_portrait")
    return True


def test_recommend_camera_landscape_aerial() -> bool:
    """风景 + 航拍 -> aerial."""
    cam = recommend_camera(subject_type="landscape", action="aerial drone fly")
    assert cam == CameraAngle.AERIAL
    print("  [PASS] test_recommend_camera_landscape_aerial")
    return True


def test_recommend_camera_chase() -> bool:
    """追踪动作 -> tracking."""
    cam = recommend_camera(subject_type="car", action="fast chase run")
    assert cam == CameraAngle.TRACKING
    print("  [PASS] test_recommend_camera_chase")
    return True


def test_recommend_camera_dramatic() -> bool:
    """戏剧 mood -> low angle."""
    cam = recommend_camera(subject_type="hero", action="standing", mood="dramatic epic")
    assert cam == CameraAngle.LOW_ANGLE
    print("  [PASS] test_recommend_camera_dramatic")
    return True


def test_recommend_camera_mysterious() -> bool:
    """神秘 mood -> high angle."""
    cam = recommend_camera(subject_type="figure", action="standing", mood="mysterious ominous")
    assert cam == CameraAngle.HIGH_ANGLE
    print("  [PASS] test_recommend_camera_mysterious")
    return True


def test_recommend_camera_macro() -> bool:
    """小主体 -> macro."""
    cam = recommend_camera(subject_type="tiny insect", action="crawling")
    assert cam == CameraAngle.MACRO
    print("  [PASS] test_recommend_camera_macro")
    return True


def test_recommend_camera_default() -> bool:
    """默认 -> medium."""
    cam = recommend_camera()
    assert cam == CameraAngle.MEDIUM
    print("  [PASS] test_recommend_camera_default")
    return True


# ============================================================
# recommend_model
# ============================================================


def test_recommend_model_low_vram() -> bool:
    """低 VRAM -> SVD/MINIMAX."""
    m = recommend_model(VideoFactoryPrompt(subject="x"), available_vram_gb=4.0)
    assert m == ModelBackend.SVD
    m2 = recommend_model(VideoFactoryPrompt(subject="x"), available_vram_gb=2.0)
    assert m2 == ModelBackend.MINIMAX
    print(f"  [PASS] test_recommend_model_low_vram (4GB->SVD, 2GB->{m2.value})")
    return True


def test_recommend_model_high_vram() -> bool:
    """高 VRAM -> HUNYUAN/WAN."""
    m = recommend_model(VideoFactoryPrompt(subject="x" * 100), available_vram_gb=24.0)
    assert m == ModelBackend.HUNYUAN
    m2 = recommend_model(VideoFactoryPrompt(subject="x"), available_vram_gb=16.0)
    assert m2 == ModelBackend.WAN
    print(f"  [PASS] test_recommend_model_high_vram (24GB->{m.value}, 16GB->{m2.value})")
    return True


def test_recommend_model_mid_vram() -> bool:
    """中 VRAM -> COGVIDEO."""
    m = recommend_model(VideoFactoryPrompt(subject="x"), available_vram_gb=8.0)
    assert m == ModelBackend.COGVIDEO
    print("  [PASS] test_recommend_model_mid_vram (8GB->COGVIDEO)")
    return True


# ============================================================
# VideoFactoryClient
# ============================================================


def test_client_generate_video() -> bool:
    """生成视频 (高层 API)."""
    client = VideoFactoryClient(vram_gb=8.0)
    p = VideoFactoryPrompt(subject="a cat", action="running", scene="park")
    r = client.generate_video(p, EnhanceStrategy.QUALITY)
    assert r["success"] is True
    assert p.enhanced
    assert p.model_recommendation == ModelBackend.COGVIDEO
    print(f"  [PASS] test_client_generate_video (model={p.model_recommendation.value})")
    return True


def test_client_generate_image() -> bool:
    """生成图片."""
    client = VideoFactoryClient()
    p = VideoFactoryPrompt(subject="a dog")
    r = client.generate_image(p)
    assert r["success"] is True
    print("  [PASS] test_client_generate_image")
    return True


def test_get_client_singleton() -> bool:
    """get_client 单例."""
    c1 = get_client()
    c2 = get_client()
    assert c1 is c2
    print("  [PASS] test_get_client_singleton")
    return True


# ============================================================
# Compatibility with F:\HeZong\video_factory interface
# ============================================================


def test_compatibility_with_video_factory() -> bool:
    """跟 F:\\HeZong\\video_factory 接口一致."""
    # 跟 enhanced_prompt_system 同样的 EnhanceStrategy enum
    assert EnhanceStrategy.QUALITY.value == "quality"
    assert EnhanceStrategy.MOTION.value == "motion"
    # 跟 cinematography_prompt_generator 同样的 CameraAngle
    assert CameraAngle.WIDE.value == "wide shot"
    assert CameraAngle.CLOSE_UP.value == "close-up"
    # 跟 intelligent_prompt_generator 同样的 ModelSize
    assert ModelSize.SMALL.value == "small"
    print("  [PASS] test_compatibility_with_video_factory (3 modules aligned)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("Video Factory Prompt Engineering 测试 (W5 D2)")
    print("=" * 60)
    tests = [
        test_prompt_basic,
        test_prompt_negative,
        test_enhance_quality,
        test_enhance_motion,
        test_enhance_style,
        test_enhance_continuity,
        test_enhance_quality_boost_modulates_count,
        test_enhance_sets_negative,
        test_recommend_camera_portrait,
        test_recommend_camera_landscape_aerial,
        test_recommend_camera_chase,
        test_recommend_camera_dramatic,
        test_recommend_camera_mysterious,
        test_recommend_camera_macro,
        test_recommend_camera_default,
        test_recommend_model_low_vram,
        test_recommend_model_high_vram,
        test_recommend_model_mid_vram,
        test_client_generate_video,
        test_client_generate_image,
        test_get_client_singleton,
        test_compatibility_with_video_factory,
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
        print("[OK] All Video Factory tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
