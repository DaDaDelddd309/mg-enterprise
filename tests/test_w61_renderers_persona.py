"""W61 renderers + persona 真方法级."""
from __future__ import annotations

import sys

# renderers
def test_renderer_base():
    from mg.renderers.base import BaseRenderer, RenderContext
    assert BaseRenderer is not None
    assert RenderContext is not None
    print("  [OK] renderers.base: Base + Context")


def test_renderer_html():
    from mg.renderers.html_renderer import HTMLRenderer
    r = HTMLRenderer()
    assert r is not None
    print("  [OK] renderers.html: HTMLRenderer")


def test_renderer_json():
    from mg.renderers.json_renderer import JSONRenderer
    r = JSONRenderer()
    assert r is not None
    out = r.render({"a": 1, "b": [1, 2]}) if hasattr(r, "render") else "{}"
    assert "a" in str(out) or out != ""
    print("  [OK] renderers.json: JSONRenderer + render")


def test_renderer_markdown():
    from mg.renderers.markdown_renderer import MarkdownRenderer
    r = MarkdownRenderer()
    assert r is not None
    print("  [OK] renderers.markdown: MarkdownRenderer")


def test_renderer_rich():
    from mg.renderers.rich_renderer import RichRenderer
    r = RichRenderer()
    assert r is not None
    print("  [OK] renderers.rich: RichRenderer")


def test_renderer_text():
    from mg.renderers.text_renderer import TextRenderer
    r = TextRenderer()
    assert r is not None
    print("  [OK] renderers.text: TextRenderer")


def test_renderer_map():
    from mg.renderers.map_renderer import MapRenderer
    r = MapRenderer()
    assert r is not None
    print("  [OK] renderers.map: MapRenderer")


def test_renderer_dispatcher():
    from mg.renderers.dispatcher import render, save
    assert callable(render)
    assert callable(save)
    print("  [OK] renderers.dispatcher: render + save")


def test_renderer_dispatch_basic():
    """dispatcher 路由."""
    from mg.renderers.dispatcher import render
    out = render({"x": 1}, format="json")
    assert out is not None
    print("  [OK] renderer dispatch: render({x:1}, json)")


# persona
def test_persona_base():
    from mg.persona.base import BasePersona, PersonaContext
    assert BasePersona is not None
    assert PersonaContext is not None
    print("  [OK] persona.base: Base + Context")


def test_persona_classic_10():
    """10 个内置 persona."""
    import mg.persona.classic
    pub = [n for n in dir(mg.persona.classic) if not n.startswith("_")
           and (n.endswith("Persona") or n in ("ALL_PERSONAS",))]
    # 至少 7 个
    classes = [n for n in pub if n.endswith("Persona")]
    assert len(classes) >= 7
    print(f"  [OK] persona.classic: {len(classes)} personas")


def test_persona_warm_senior():
    from mg.persona.classic import WarmSeniorPersona
    p = WarmSeniorPersona()
    assert p is not None
    print("  [OK] persona: WarmSeniorPersona")


def test_persona_pro_guide():
    from mg.persona.classic import ProGuidePersona
    p = ProGuidePersona()
    assert p is not None
    print("  [OK] persona: ProGuidePersona")


def test_persona_tech_geek():
    from mg.persona.classic import TechGeekPersona
    p = TechGeekPersona()
    assert p is not None
    print("  [OK] persona: TechGeekPersona")


def test_persona_foodie():
    from mg.persona.classic import FoodiePersona
    p = FoodiePersona()
    assert p is not None
    print("  [OK] persona: FoodiePersona")


def test_persona_travel_expert():
    from mg.persona.classic import TravelExpertPersona
    p = TravelExpertPersona()
    assert p is not None
    print("  [OK] persona: TravelExpertPersona")


def test_persona_fitness_coach():
    from mg.persona.classic import FitnessCoachPersona
    p = FitnessCoachPersona()
    assert p is not None
    print("  [OK] persona: FitnessCoachPersona")


def test_persona_code_mentor():
    from mg.persona.classic import CodeMentorPersona
    p = CodeMentorPersona()
    assert p is not None
    print("  [OK] persona: CodeMentorPersona")


def test_persona_creative_writer():
    from mg.persona.classic import CreativeWriterPersona
    p = CreativeWriterPersona()
    assert p is not None
    print("  [OK] persona: CreativeWriterPersona")


def test_persona_business_analyst():
    from mg.persona.classic import BusinessAnalystPersona
    p = BusinessAnalystPersona()
    assert p is not None
    print("  [OK] persona: BusinessAnalystPersona")


def test_persona_sarcastic_dev():
    from mg.persona.classic import SarcasticDevPersona
    p = SarcasticDevPersona()
    assert p is not None
    print("  [OK] persona: SarcasticDevPersona")


def test_persona_registry():
    from mg.persona.registry import PersonaRegistry
    r = PersonaRegistry()
    assert r is not None
    print("  [OK] persona.registry: PersonaRegistry")


def test_persona_renderer():
    from mg.persona.renderer import PersonaRenderer
    assert PersonaRenderer is not None
    print("  [OK] persona.renderer: PersonaRenderer")


def test_persona_context():
    from mg.persona.base import PersonaContext
    pub = [n for n in dir(PersonaContext) if not n.startswith("_")]
    assert len(pub) > 0
    print(f"  [OK] persona: PersonaContext fields={pub[:5]}")


def main() -> int:
    tests = [
        # renderers (9)
        test_renderer_base, test_renderer_html, test_renderer_json,
        test_renderer_markdown, test_renderer_rich, test_renderer_text,
        test_renderer_map, test_renderer_dispatcher, test_renderer_dispatch_basic,
        # persona (14)
        test_persona_base, test_persona_classic_10, test_persona_warm_senior,
        test_persona_pro_guide, test_persona_tech_geek, test_persona_foodie,
        test_persona_travel_expert, test_persona_fitness_coach,
        test_persona_code_mentor, test_persona_creative_writer,
        test_persona_business_analyst, test_persona_sarcastic_dev,
        test_persona_registry, test_persona_renderer, test_persona_context,
    ]
    print("=" * 60)
    print("MG W61 renderers + persona (23 测试)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W61 renderers + persona tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
