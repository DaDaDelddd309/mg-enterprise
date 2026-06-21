"""MG Persona Layer - 助手性格层.

10 个内置 Persona, 每个定义:
    - 说话风格
    - 系统提示词
    - 默认 greeting / signature
    - 适合的场景
"""

# noqa: A-G01 (god module by design)


from mg.persona.base import BasePersona, PersonaContext
from mg.persona.registry import PersonaRegistry
from mg.persona.classic import (
    WarmSeniorPersona, ProGuidePersona, TechGeekPersona, FoodiePersona,
    TravelExpertPersona, FitnessCoachPersona, CodeMentorPersona,
    CreativeWriterPersona, BusinessAnalystPersona, SarcasticDevPersona,
)
from mg.persona.renderer import PersonaRenderer, render_with_persona

__all__ = [
    "BasePersona",
    "PersonaContext",
    "PersonaRegistry",
    "WarmSeniorPersona",
    "ProGuidePersona",
    "TechGeekPersona",
    "FoodiePersona",
    "TravelExpertPersona",
    "FitnessCoachPersona",
    "CodeMentorPersona",
    "CreativeWriterPersona",
    "BusinessAnalystPersona",
    "SarcasticDevPersona",
    "PersonaRenderer",
    "render_with_persona",
]
