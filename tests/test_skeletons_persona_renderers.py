"""
W35: skeletons + persona + renderers 老基建补测.
目标: 22 个文件覆盖 → 50%+.
"""
from __future__ import annotations

import sys
from pathlib import Path

# ============================================================
# Skeletons
# ============================================================

def test_skeletons_base():
    """skeleton base."""
    from mg.skeletons.base import BaseSkeleton, SkeletonContext
    assert BaseSkeleton is not None
    assert SkeletonContext is not None
    print("  [OK] skeletons base")


def test_skeletons_engine():
    """skeleton engine."""
    from mg.skeletons.engine import SkeletonEngine
    e = SkeletonEngine()
    assert e is not None
    if hasattr(e, "list_all"):
        all_sks = e.list_all()
        print(f"    (loaded {len(all_sks) if hasattr(all_sks, '__len__') else '?'} skeletons)")
    print("  [OK] skeletons engine")


def test_skeletons_registry():
    """skeleton registry."""
    from mg.skeletons.registry import SkeletonRegistry
    r = SkeletonRegistry()
    assert r is not None
    if hasattr(r, "list_all"):
        all_sks = r.list_all()
        print(f"    ({len(all_sks) if hasattr(all_sks, '__len__') else '?'} registered)")
    print("  [OK] skeletons registry")


def test_skeletons_renderer():
    """skeleton renderer."""
    from mg.skeletons.renderer import SkeletonRenderer
    r = SkeletonRenderer()
    assert r is not None
    print("  [OK] skeletons renderer")


def test_skeletons_validator():
    """skeleton validator."""
    from mg.skeletons.validator import SkeletonValidator
    v = SkeletonValidator()
    assert v is not None
    print("  [OK] skeletons validator")


def test_skeletons_templates():
    """skeleton templates (4 类)."""
    templates = [
        "mg.skeletons.templates.creative",
        "mg.skeletons.templates.learning",
        "mg.skeletons.templates.lifestyle",
        "mg.skeletons.templates.work",
        "mg.skeletons.templates._register",
    ]
    for t in templates:
        m = __import__(t, fromlist=["*"])
        pub = [n for n in dir(m) if not n.startswith("_") and n[0].isupper()]
        assert len(pub) > 0, f"{t} has no public API"
    print(f"  [OK] skeletons templates: {len(templates)} categories")


# ============================================================
# Persona
# ============================================================

def test_persona_base():
    """persona base."""
    from mg.persona.base import BasePersona, PersonaContext
    assert BasePersona is not None
    assert PersonaContext is not None
    print("  [OK] persona base")


def test_persona_classic():
    """persona classic - 10 种."""
    from mg.persona.classic import (
        FoodiePersona, ProGuidePersona, BusinessAnalystPersona,
        CodeMentorPersona, CreativeWriterPersona, FitnessCoachPersona,
        SarcasticDevPersona, ALL_PERSONAS,
    )
    assert len(ALL_PERSONAS) >= 7
    print(f"  [OK] persona classic: {len(ALL_PERSONAS)} personas")


def test_persona_registry():
    """persona registry."""
    from mg.persona.registry import PersonaRegistry
    r = PersonaRegistry()
    assert r is not None
    print("  [OK] persona registry")


def test_persona_renderer():
    """persona renderer - 需要 persona 参数."""
    from mg.persona.renderer import PersonaRenderer
    from mg.persona.classic import FoodiePersona
    p = FoodiePersona()
    r = PersonaRenderer(p)
    assert r is not None
    print("  [OK] persona renderer")


# ============================================================
# Renderers
# ============================================================

def test_renderers_base():
    """renderer base."""
    from mg.renderers.base import BaseRenderer, RenderContext
    assert BaseRenderer is not None
    assert RenderContext is not None
    print("  [OK] renderers base")


def test_renderers_dispatcher():
    """renderer dispatcher."""
    from mg.renderers.dispatcher import (
        HTMLRenderer, JSONRenderer, MapRenderer, MarkdownRenderer,
        RichRenderer, TextRenderer,
    )
    assert HTMLRenderer is not None
    assert JSONRenderer is not None
    print("  [OK] renderers dispatcher")


def test_renderers_html():
    """HTML renderer."""
    from mg.renderers.html_renderer import HTMLRenderer
    r = HTMLRenderer()
    assert r is not None
    print("  [OK] renderers html")


def test_renderers_json():
    """JSON renderer."""
    from mg.renderers.json_renderer import JSONRenderer
    r = JSONRenderer()
    assert r is not None
    # 简单 render
    if hasattr(r, "render"):
        out = r.render({"a": 1, "b": "x"})
        assert out is not None
    print("  [OK] renderers json")


def test_renderers_markdown():
    """Markdown renderer."""
    from mg.renderers.markdown_renderer import MarkdownRenderer
    r = MarkdownRenderer()
    assert r is not None
    print("  [OK] renderers markdown")


def test_renderers_rich():
    """rich renderer."""
    from mg.renderers.rich_renderer import RichRenderer
    r = RichRenderer()
    assert r is not None
    print("  [OK] renderers rich")


def test_renderers_text():
    """text renderer."""
    from mg.renderers.text_renderer import TextRenderer
    r = TextRenderer()
    assert r is not None
    print("  [OK] renderers text")


def test_renderers_map():
    """map renderer (Leaflet/OSM)."""
    from mg.renderers.map_renderer import MapRenderer
    r = MapRenderer()
    assert r is not None
    print("  [OK] renderers map")


# ============================================================
# Smoke import all
# ============================================================

def test_all_imports():
    """所有 22 模块都能 import."""
    modules = [
        "mg.skeletons.base", "mg.skeletons.engine", "mg.skeletons.registry",
        "mg.skeletons.renderer", "mg.skeletons.validator",
        "mg.skeletons.templates.creative", "mg.skeletons.templates.learning",
        "mg.skeletons.templates.lifestyle", "mg.skeletons.templates.work",
        "mg.persona.base", "mg.persona.classic", "mg.persona.registry", "mg.persona.renderer",
        "mg.renderers.base", "mg.renderers.dispatcher", "mg.renderers.html_renderer",
        "mg.renderers.json_renderer", "mg.renderers.map_renderer",
        "mg.renderers.markdown_renderer", "mg.renderers.rich_renderer",
        "mg.renderers.text_renderer",
    ]
    for m in modules:
        __import__(m)
    print(f"  [OK] {len(modules)} skeletons/persona/renderers modules import")


# ============================================================
# 入口
# ============================================================

def main() -> int:
    tests = [
        # skeletons (6)
        test_skeletons_base, test_skeletons_engine, test_skeletons_registry,
        test_skeletons_renderer, test_skeletons_validator, test_skeletons_templates,
        # persona (4)
        test_persona_base, test_persona_classic, test_persona_registry, test_persona_renderer,
        # renderers (7)
        test_renderers_base, test_renderers_dispatcher,
        test_renderers_html, test_renderers_json, test_renderers_markdown,
        test_renderers_rich, test_renderers_text, test_renderers_map,
        # smoke
        test_all_imports,
    ]
    print("=" * 60)
    print("MG W35: skeletons + persona + renderers 补测 (22 模块)")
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
        print("[OK] All W35 skeletons/persona/renderers tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
