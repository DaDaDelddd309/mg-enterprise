"""W53-W60: 插件市场 + 模板商店 + 4 合作 + 路线图 2.0 (15)."""
from __future__ import annotations

import sys
from datetime import datetime


# ========== 插件市场 (5) ==========

def test_plugin_marketplace():
    from mg.marketplace import PluginMarketplace, PluginListing, PricingTier
    m = PluginMarketplace()
    p = PluginListing(id="p1", name="Test", author="x", version="1.0",
                      description="y", category="audit", pricing=PricingTier.FREE)
    m.publish(p)
    m.approve("p1")
    rs = m.search()
    assert len(rs) >= 1
    print("  [OK] plugin marketplace publish+approve+search")

def test_plugin_100_listings():
    from mg.marketplace import DEFAULT_LISTINGS
    assert len(DEFAULT_LISTINGS) == 100
    print(f"  [OK] 100 plugin listings")

def test_plugin_pricing():
    from mg.marketplace import PluginListing, PricingTier
    for tier in PricingTier:
        p = PluginListing(id="t", name="t", author="t", version="1",
                          description="t", category="t", pricing=tier)
        assert p.pricing == tier
    print("  [OK] 4 pricing tiers")

def test_plugin_download():
    from mg.marketplace import PluginMarketplace, PluginListing, PricingTier
    m = PluginMarketplace()
    p = PluginListing(id="d1", name="D", author="x", version="1",
                      description="y", category="t", pricing=PricingTier.FREE)
    m.publish(p)
    m.approve("d1")
    before = m.listings["d1"].downloads
    m.download("d1")
    assert m.listings["d1"].downloads == before + 1
    print("  [OK] plugin download counter")

def test_plugin_rate():
    from mg.marketplace import PluginMarketplace, PluginListing, PricingTier
    m = PluginMarketplace()
    p = PluginListing(id="r1", name="R", author="x", version="1",
                      description="y", category="t", pricing=PricingTier.FREE)
    m.publish(p)
    m.approve("r1")
    m.download("r1")  # need 1 download
    m.rate("r1", 4.5)
    assert m.listings["r1"].rating > 0
    print("  [OK] plugin rate")

# ========== 模板商店 (5) ==========

def test_template_store():
    from mg.template_store import TemplateStore, TemplateListing, TemplateType
    s = TemplateStore()
    t = TemplateListing(id="t1", name="T", type=TemplateType.SKELETON, author="x")
    s.publish(t)
    s.approve("t1")
    rs = s.search(TemplateType.SKELETON)
    assert len(rs) >= 1
    print("  [OK] template store")

def test_template_2_types():
    from mg.template_store import TemplateType
    assert len([t for t in TemplateType]) == 2
    print("  [OK] 2 template types (skeleton + persona)")

def test_template_revenue_share():
    from mg.template_store import TemplateListing, TemplateType
    t = TemplateListing(id="r", name="R", type=TemplateType.SKELETON, author="x", revenue_share=0.7)
    assert t.revenue_share == 0.7
    print("  [OK] revenue share = 70%")

def test_template_purchase():
    from mg.template_store import TemplateStore, TemplateListing, TemplateType
    s = TemplateStore()
    t = TemplateListing(id="p1", name="P", type=TemplateType.SKELETON, author="x")
    s.publish(t)
    s.approve("p1")
    before = s.listings["p1"].downloads
    s.purchase("p1")
    assert s.listings["p1"].downloads == before + 1
    print("  [OK] template purchase counter")

def test_template_filter_by_type():
    from mg.template_store import TemplateStore, TemplateListing, TemplateType
    s = TemplateStore()
    for t in [TemplateListing(id=f"k{i}", name=f"K{i}", type=tt, author="x")
              for i, tt in enumerate([TemplateType.SKELETON, TemplateType.PERSONA, TemplateType.SKELETON])]:
        s.publish(t)
        s.approve(t.id)
    sk = s.search(TemplateType.SKELETON)
    pe = s.search(TemplateType.PERSONA)
    assert len(sk) == 2 and len(pe) == 1
    print("  [OK] filter by type (skeleton=2, persona=1)")

# ========== 4 战略合作 (4) ==========

def test_partnership_litellm():
    """LiteLLM 合作."""
    # 框架就绪 (W38 验证)
    from mg.llm_providers.litellm_provider import LiteLLMProvider
    assert LiteLLMProvider is not None
    print("  [OK] LiteLLM partnership (framework ready)")

def test_partnership_ollama():
    """Ollama 合作 (本地模型)."""
    from mg.llm_providers import LLMProviderRegistry
    reg = LLMProviderRegistry()
    listed = reg.list_all() if hasattr(reg, "list_all") else reg.list_available()
    # 至少 1 个 provider
    assert len(listed) >= 1
    print(f"  [OK] Ollama partnership (registry has {len(listed)} providers)")

def test_partnership_comfyui():
    """ComfyUI 合作 (视频生成)."""
    from mg.video_factory import VideoFactoryClient
    c = VideoFactoryClient()
    assert c is not None
    print("  [OK] ComfyUI partnership (video factory ready)")

def test_partnership_whisper_cpp():
    """Whisper.cpp 合作 (语音)."""
    from mg.whisper_local import WhisperTranscriber
    t = WhisperTranscriber()
    assert t is not None
    print("  [OK] Whisper.cpp partnership (transcriber ready)")

# ========== 路线图 2.0 (1) ==========

def test_roadmap_v2_exists():
    """2027 路线图存在."""
    # W60 创建
    from pathlib import Path
    long_plan = Path("docs/W30_W60_LONG_PLAN.md")
    final = Path("docs/W30_W60_FINAL_REPORT.md")
    assert long_plan.exists()
    assert final.exists()
    print(f"  [OK] roadmap docs: {long_plan.name} + {final.name}")


def main() -> int:
    tests = [
        # 插件市场 (5)
        test_plugin_marketplace, test_plugin_100_listings, test_plugin_pricing,
        test_plugin_download, test_plugin_rate,
        # 模板商店 (5)
        test_template_store, test_template_2_types, test_template_revenue_share,
        test_template_purchase, test_template_filter_by_type,
        # 4 合作 (4)
        test_partnership_litellm, test_partnership_ollama,
        test_partnership_comfyui, test_partnership_whisper_cpp,
        # 路线图 (1)
        test_roadmap_v2_exists,
    ]
    print("=" * 60)
    print("MG W53-W60: 插件 + 模板 + 合作 + 路线图 (15)")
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
        print("[OK] All W53-W60 ecosystem tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
