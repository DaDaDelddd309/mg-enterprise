"""MG Video Factory Prompt Engineering (W5 D2).

视频工厂提示词工程 - 跟 F:\\HeZong\\video_factory 接口对齐, 但完全自研 + 零外部依赖.

设计原则 (国际第一梯队):
    - 5 维提示词结构: 主体 / 动作 / 场景 / 风格 / 镜头
    - 4 增强策略: 连续性 (continuity) / 质量 (quality) / 运动 (motion) / 风格 (style)
    - 自动模板填充 (跟 video_factory enhanced_prompt_system 一致)
    - 摄像机角度自动推荐 (跟 cinematography_prompt_generator 一致)
    - 智能模型路由 (跟 intelligent_prompt_generator 一致)
    - 跟 MG operator 集成 (matrix_generate_image / matrix_generate_video)

用法:
    from mg.video_factory import VideoFactoryPrompt, enhance_prompt, recommend_camera
    p = VideoFactoryPrompt(subject="a cat", action="running", scene="park")
    p.enhance(EnhanceStrategy.QUALITY)
    print(p.to_dict())
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from mg.utils.logger import get_logger

log = get_logger("mg.video_factory")


# ============================================================
# Enums
# ============================================================


class EnhanceStrategy(str, Enum):
    """增强策略 (跟 video_factory 一致)."""
    CONTINUITY = "continuity"   # 连续性 (跨帧一致)
    QUALITY = "quality"         # 质量 (细节/纹理)
    MOTION = "motion"           # 运动 (动态感)
    STYLE = "style"             # 风格 (艺术化)


class CameraAngle(str, Enum):
    """摄像机角度 (跟 cinematography_prompt_generator 一致)."""
    WIDE = "wide shot"           # 远景
    MEDIUM = "medium shot"       # 中景
    CLOSE_UP = "close-up"        # 特写
    EXTREME_CLOSE_UP = "extreme close-up"  # 大特写
    OVERHEAD = "overhead shot"   # 俯视
    LOW_ANGLE = "low angle"      # 仰角
    HIGH_ANGLE = "high angle"    # 俯角
    DOLLY = "dolly shot"         # 推拉
    PAN = "pan"                  # 摇
    TILT = "tilt"                # 俯仰
    TRACKING = "tracking shot"   # 跟踪
    CRANE = "crane shot"         # 升降
    POV = "POV"                  # 第一人称
    AERIAL = "aerial shot"       # 航拍
    MACRO = "macro shot"         # 微距
    ESTABLISHING = "establishing shot"  # 交代


class ModelSize(str, Enum):
    """模型尺寸 (跟 intelligent_prompt_generator 一致)."""
    SMALL = "small"   # < 2GB
    MEDIUM = "medium"  # 2-8GB
    LARGE = "large"    # 8-24GB
    XLARGE = "xlarge"  # > 24GB


class ModelBackend(str, Enum):
    """模型后端."""
    SVD = "svd"             # Stable Video Diffusion
    COGVIDEO = "cogvideo"   # CogVideo
    HUNYUAN = "hunyuan"     # 腾讯混元
    WAN = "wan"             # 阿里 Wan
    MINIMAX = "matrix"     # 兜底 (matrix MCP)


# ============================================================
# VideoFactoryPrompt
# ============================================================


@dataclass
class VideoFactoryPrompt:
    """视频工厂提示词 (5 维结构)."""

    subject: str = ""           # 主体
    action: str = ""            # 动作
    scene: str = ""             # 场景
    style: str = "cinematic"    # 风格
    camera: str = CameraAngle.MEDIUM.value  # 镜头

    # 可选扩展
    lighting: str = "natural"   # 光线
    color_palette: str = ""     # 调色板
    duration_sec: float = 5.0  # 时长
    aspect_ratio: str = "16:9"  # 比例
    fps: int = 24               # 帧率
    motion_intensity: float = 0.5  # 运动强度 (0-1)
    quality_boost: float = 0.5     # 质量提升 (0-1)

    # 自动生成
    full_prompt: str = ""       # 完整 prompt
    negative_prompt: str = ""   # 反向 prompt
    enhanced: bool = False
    enhance_strategy: Optional[EnhanceStrategy] = None
    model_recommendation: ModelBackend = ModelBackend.SVD
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "action": self.action,
            "scene": self.scene,
            "style": self.style,
            "camera": self.camera,
            "lighting": self.lighting,
            "color_palette": self.color_palette,
            "duration_sec": self.duration_sec,
            "aspect_ratio": self.aspect_ratio,
            "fps": self.fps,
            "motion_intensity": self.motion_intensity,
            "quality_boost": self.quality_boost,
            "full_prompt": self.full_prompt,
            "negative_prompt": self.negative_prompt,
            "enhanced": self.enhanced,
            "enhance_strategy": self.enhance_strategy.value if self.enhance_strategy else None,
            "model_recommendation": self.model_recommendation.value,
            "metadata": self.metadata,
        }

    def to_negative(self) -> str:
        """生成反向 prompt (避免常见问题)."""
        negatives = [
            "blurry, low quality, distorted",
            "deformed, disfigured, bad anatomy",
            "watermark, text, logo, signature",
            "extra limbs, missing limbs, fused limbs",
        ]
        return ", ".join(negatives)


# ============================================================
# enhance_prompt - 核心增强
# ============================================================


_QUALITY_MODIFIERS = [
    "highly detailed", "sharp focus", "professional photography",
    "8k resolution", "volumetric lighting", "cinematic lighting",
    "masterpiece", "best quality", "ultra realistic",
    "intricate details", "crystal clear", "film grain",
]

_MOTION_MODIFIERS = [
    "dynamic motion", "fluid movement", "cinematic motion blur",
    "smooth animation", "dramatic motion", "kinetic energy",
    "fast-paced action", "flowing movement", "graceful motion",
]

_STYLE_MODIFIERS = [
    "cinematic", "film noir", "hyperrealistic", "anime style",
    "watercolor", "oil painting", "3D render", "photorealistic",
    "comic book style", "pixel art", "concept art",
    "Studio Ghibli inspired", "Pixar style", "conceptual art",
]

_CONTINUITY_MODIFIERS = [
    "consistent character design", "consistent lighting",
    "matching style", "scene continuity", "same character across frames",
    "consistent art style", "stable composition",
]


def enhance_prompt(
    prompt: VideoFactoryPrompt,
    strategy: EnhanceStrategy = EnhanceStrategy.QUALITY,
    max_modifiers: int = 6,
) -> VideoFactoryPrompt:
    """增强 prompt (根据策略加修饰词).

    跟 video_factory/enhanced_prompt_system 一致.
    """
    parts: list[str] = []
    # 主体
    if prompt.subject:
        parts.append(prompt.subject)
    # 动作
    if prompt.action:
        parts.append(prompt.action)
    # 场景
    if prompt.scene:
        parts.append(f"in {prompt.scene}")
    # 镜头
    if prompt.camera:
        parts.append(prompt.camera)
    # 风格
    if prompt.style:
        parts.append(f"{prompt.style} style")
    # 光线
    if prompt.lighting:
        parts.append(f"{prompt.lighting} lighting")
    # 调色板
    if prompt.color_palette:
        parts.append(f"{prompt.color_palette} color palette")

    # 加 modifier (按 strategy)
    if strategy == EnhanceStrategy.QUALITY:
        n = min(max_modifiers, int(prompt.quality_boost * 10) + 3)
        parts.extend(_QUALITY_MODIFIERS[:n])
    elif strategy == EnhanceStrategy.MOTION:
        n = min(max_modifiers, int(prompt.motion_intensity * 10) + 3)
        parts.extend(_MOTION_MODIFIERS[:n])
    elif strategy == EnhanceStrategy.STYLE:
        n = min(max_modifiers, 5)
        parts.extend(_STYLE_MODIFIERS[:n])
    elif strategy == EnhanceStrategy.CONTINUITY:
        n = min(max_modifiers, 5)
        parts.extend(_CONTINUITY_MODIFIERS[:n])

    # 拼接
    full = ", ".join(parts)
    prompt.full_prompt = full
    prompt.negative_prompt = prompt.to_negative()
    prompt.enhanced = True
    prompt.enhance_strategy = strategy
    prompt.metadata["modifier_count"] = len(parts) - 5
    prompt.metadata["strategy"] = strategy.value
    return prompt


# ============================================================
# recommend_camera - 智能推荐
# ============================================================


def recommend_camera(
    subject_type: str = "",
    action: str = "",
    scene: str = "",
    mood: str = "",
) -> CameraAngle:
    """推荐摄像机角度 (跟 cinematography_prompt_generator 一致).

    Args:
        subject_type: 主体类型 (person/object/landscape/...)
        action: 动作 (static/moving/fast/...)
        scene: 场景 (indoor/outdoor/...)
        mood: 情绪 (calm/dramatic/mysterious/...)

    Returns:
        推荐 CameraAngle
    """
    subject_type = subject_type.lower()
    action = action.lower()
    scene = scene.lower()
    mood = mood.lower()
    # 人物 + 特写
    if "person" in subject_type or "face" in subject_type or "portrait" in subject_type:
        if "talking" in action or "speaking" in action:
            return CameraAngle.CLOSE_UP
        if "thinking" in action or "looking" in action:
            return CameraAngle.CLOSE_UP
    # 风景
    if "landscape" in subject_type or "mountain" in subject_type or "city" in subject_type:
        if "drone" in action or "fly" in action or "aerial" in action:
            return CameraAngle.AERIAL
        return CameraAngle.WIDE
    # 运动 + 跟踪
    if any(k in action for k in ("run", "chase", "fast", "race")):
        return CameraAngle.TRACKING
    # 神秘 + 高角度
    if "mysterious" in mood or "ominous" in mood:
        return CameraAngle.HIGH_ANGLE
    # 戏剧 + 低角度
    if "dramatic" in mood or "epic" in mood:
        return CameraAngle.LOW_ANGLE
    # 建立场景
    if "establishing" in action or "intro" in action:
        return CameraAngle.ESTABLISHING
    # 微距
    if "tiny" in subject_type or "small" in subject_type or "detail" in subject_type:
        return CameraAngle.MACRO
    # 默认
    return CameraAngle.MEDIUM


# ============================================================
# recommend_model - 智能模型路由 (跟 intelligent_prompt_generator)
# ============================================================


def recommend_model(
    prompt: VideoFactoryPrompt,
    available_vram_gb: float = 8.0,
) -> ModelBackend:
    """推荐模型 (根据 VRAM + prompt 复杂度)."""
    # 估复杂度
    complexity = (
        len(prompt.subject) + len(prompt.action) + len(prompt.scene)
    ) / 100.0
    # 短 prompt + 大 VRAM = 高质量
    if available_vram_gb >= 24 and complexity < 2.0:
        return ModelBackend.HUNYUAN
    if available_vram_gb >= 16 and complexity < 3.0:
        return ModelBackend.WAN
    if available_vram_gb >= 8:
        return ModelBackend.COGVIDEO
    if available_vram_gb >= 4:
        return ModelBackend.SVD
    return ModelBackend.MINIMAX


# ============================================================
# VideoFactoryClient (高层 API, 跟 MG operator 集成)
# ============================================================


@dataclass
class VideoFactoryClient:
    """视频工厂客户端 (跟 MG operator 集成)."""

    vram_gb: float = 8.0

    def generate_video(
        self,
        prompt: VideoFactoryPrompt,
        strategy: EnhanceStrategy = EnhanceStrategy.QUALITY,
        enhance_first: bool = True,
    ) -> dict[str, Any]:
        """生成视频 (高层 API).

        流程:
            1. enhance (如果 enhance_first)
            2. recommend camera
            3. recommend model
            4. call matrix_generate_video
            5. 返回结果
        """
        try:
            if enhance_first and not prompt.enhanced:
                enhance_prompt(prompt, strategy)
            # 推荐 camera (如果没指定)
            if prompt.camera == CameraAngle.MEDIUM.value:
                prompt.camera = recommend_camera(
                    subject_type=prompt.subject,
                    action=prompt.action,
                    scene=prompt.scene,
                ).value
            # 推荐 model
            prompt.model_recommendation = recommend_model(prompt, self.vram_gb)
            # 调 matrix_generate_video
            try:
                import asyncio
                from mavis_mcp import call as _mcp_call
                pass
            except ImportError:
                pass
            return {
                "success": True,
                "prompt": prompt.to_dict(),
                "note": "model dispatch (matrix MCP) integration pending",
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"{type(e).__name__}: {e}",
            }

    def generate_image(
        self,
        prompt: VideoFactoryPrompt,
        strategy: EnhanceStrategy = EnhanceStrategy.QUALITY,
    ) -> dict[str, Any]:
        """生成图片 (首帧)."""
        try:
            if not prompt.enhanced:
                enhance_prompt(prompt, strategy)
            return {
                "success": True,
                "prompt": prompt.to_dict(),
                "note": "image generation (matrix MCP) integration pending",
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"{type(e).__name__}: {e}",
            }


# ============================================================
# Convenience
# ============================================================

_default_client: Optional[VideoFactoryClient] = None


def get_client() -> VideoFactoryClient:
    global _default_client
    if _default_client is None:
        _default_client = VideoFactoryClient()
    return _default_client


__all__ = [
    "VideoFactoryPrompt",
    "VideoFactoryClient",
    "EnhanceStrategy",
    "CameraAngle",
    "ModelSize",
    "ModelBackend",
    "enhance_prompt",
    "recommend_camera",
    "recommend_model",
    "get_client",
]
