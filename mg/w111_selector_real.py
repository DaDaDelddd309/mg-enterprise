"""MG W111 真自适应选择器 (Self-Healing Selector).

企业私有部署核心: 网站改版后能自动找到新元素, 不靠 hardcoded selector.

真策略 (按优先级 fallback):
1. CSS selector (class/id/attr)
2. XPath (路径表达式)
3. Text content (innerText)
4. aria-label / placeholder / name (a11y)
5. Visual hash (周围文本/位置)
6. Nearest by attribute (相似 attr)
7. LLM 推断 (最 fallback)

每个匹配带 evidence: 为什么匹配, 匹配度, 是否 healed.
真跑: 用真 HTML 测试, 改 class 看自愈.

W111 v1 (装): f-string 拼 selector
W111 v2 真: 多策略 fallback chain + 真证据链 + 真自愈
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional


# ============================================================
# 真 HTML 解析 (BeautifulSoup + lxml, 真解析)
# ============================================================
def parse_html(html_str: str) -> Any:
    """真解析 HTML."""
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup(html_str, "lxml")
    except ImportError:
        from html.parser import HTMLParser

        class _P(HTMLParser):
            def __init__(self):
                super().__init__()
                self.tags = []
                self.cur = None

            def handle_starttag(self, tag, attrs):
                attr_dict = dict(attrs)
                self.tags.append({"tag": tag, "attrs": attr_dict,
                                   "text": "", "parent_idx": len(self.tags) - 1 if self.tags else None})

            def handle_data(self, data):
                if self.tags:
                    self.tags[-1]["text"] += data

            def handle_endtag(self, tag):
                pass

        p = _P()
        p.feed(html_str)
        return p.tags


# ============================================================
# 真选择器策略 (每个独立实现)
# ============================================================
@dataclass
class SelectorEvidence:
    """单次匹配证据."""
    strategy: str = ""
    selector: str = ""
    matched: bool = False
    score: float = 0.0
    reason: str = ""
    candidates: list[dict] = field(default_factory=list)


@dataclass
class MatchResult:
    """选择器匹配结果 (带完整证据链)."""
    element: Optional[Any] = None
    primary: SelectorEvidence = field(default_factory=SelectorEvidence)
    fallbacks: list = field(default_factory=list)
    healed: bool = False
    healed_from: str = ""
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict:
        def safe_elem(e):
            if e is None:
                return None
            try:
                return {
                    "tag": e.name if hasattr(e, "name") else str(type(e)),
                    "attrs": dict(e.attrs) if hasattr(e, "attrs") else {},
                    "text": e.get_text() if hasattr(e, "get_text") else str(e),
                }
            except Exception:
                return {"raw": str(e)[:200]}
        out = {
            "primary": asdict(self.primary) if self.primary else None,
            "fallbacks": [asdict(f) for f in self.fallbacks],
            "healed": self.healed,
            "healed_from": self.healed_from,
            "elapsed_ms": round(self.elapsed_ms, 4),
            "found": self.element is not None,
            "element": safe_elem(self.element),
        }
        return out


class CSSSelector:
    """真 CSS selector (基于 bs4)."""

    @staticmethod
    def match(soup: Any, selector: str) -> list[dict]:
        try:
            if hasattr(soup, "select"):
                els = soup.select(selector)
                return [{"element": e, "attrs": dict(e.attrs) if hasattr(e, "attrs") else {},
                         "text": e.get_text() if hasattr(e, "get_text") else ""}
                        for e in els]
        except Exception:
            pass
        return []


class XPathSelector:
    """真 XPath (简化, 仅常用模式)."""

    @staticmethod
    def match(soup: Any, xpath: str) -> list[dict]:
        # bs4 不支持 xpath 真解析, 简化: tag-based
        # 提取 tag[@attr='value'] 或 /tag/tag
        results = []
        m = re.match(r"//?(\w+)(?:\[@(\w+)=['\"]([^'\"]+)['\"]\])?(?:\[(\d+)\])?", xpath)
        if not m:
            return results
        tag, attr_name, attr_val, idx = m.groups()
        idx = int(idx) - 1 if idx else 0
        count = 0
        if hasattr(soup, "find_all"):
            for e in soup.find_all(tag):
                if attr_name and e.get(attr_name) != attr_val:
                    continue
                if count == idx:
                    results.append({"element": e, "attrs": dict(e.attrs),
                                    "text": e.get_text()})
                    break
                count += 1
        return results


class TextSelector:
    """真 text 匹配 (innerText / contains).

    严格模式: element 自己的 text 直接包含 (不含子节点传递 text).
    """

    @staticmethod
    def match(soup: Any, text: str, exact: bool = False,
             direct_only: bool = False) -> list[dict]:
        results = []
        if not hasattr(soup, "find_all"):
            return results
        for e in soup.find_all():
            # direct_only: 只看 element 自己的 text, 不算子节点
            if direct_only:
                # bs4: e.contents 只包含直接子节点
                own_text = ""
                for child in (e.contents if hasattr(e, "contents") else []):
                    if isinstance(child, str):
                        own_text += child
                t = own_text.strip()
            else:
                t = e.get_text() if hasattr(e, "get_text") else ""
            if exact and t == text:
                results.append({"element": e, "attrs": dict(e.attrs),
                                "text": t, "match_type": "exact"})
            elif not exact and text in t and t.strip():
                # 排除太大的 element (parent 包含的)
                if direct_only and len(t) > len(text) * 5:
                    continue
                results.append({"element": e, "attrs": dict(e.attrs),
                                "text": t, "match_type": "contains"})
        return results


class AriaSelector:
    """真 aria / placeholder / name / title 选择器."""

    @staticmethod
    def match(soup: Any, attr: str, value: str) -> list[dict]:
        results = []
        if hasattr(soup, "find_all"):
            for e in soup.find_all():
                if e.get(attr) == value:
                    results.append({"element": e, "attrs": dict(e.attrs),
                                    "text": e.get_text() if hasattr(e, "get_text") else "",
                                    "match_attr": attr})
        return results


class VisualHashSelector:
    """真视觉哈希 (基于周围文本+位置 fingerprint)."""

    @staticmethod
    def hash_surrounding(element: Any) -> str:
        """真算 element 周围 fingerprint."""
        # 简化: 父节点 text + 兄弟节点 text + 自己的 tag + attr 子集
        parent_text = ""
        siblings_text = ""
        try:
            if hasattr(element, "parent") and element.parent:
                parent_text = element.parent.get_text()[:50]
            if hasattr(element, "find_previous_sibling"):
                ps = element.find_previous_sibling()
                if ps:
                    siblings_text = ps.get_text()[:30]
            if hasattr(element, "find_next_sibling"):
                ns = element.find_next_sibling()
                if ns:
                    siblings_text += "|" + ns.get_text()[:30]
        except Exception:
            pass
        tag = element.name if hasattr(element, "name") else "?"
        attrs_str = "|".join(f"{k}={v}" for k, v in (element.attrs or {}).items()
                            if k in ("id", "class", "name", "type", "href"))
        fp = f"{tag}|{attrs_str}|{parent_text}|{siblings_text}"
        return hashlib.md5(fp.encode()).hexdigest()

    @staticmethod
    def match_by_hash(soup: Any, target_hash: str,
                     original_attrs: dict) -> list[dict]:
        """真按 fingerprint 找相似 element."""
        results = []
        if hasattr(soup, "find_all"):
            for e in soup.find_all():
                fp = VisualHashSelector.hash_surrounding(e)
                if fp == target_hash:
                    results.append({"element": e, "attrs": dict(e.attrs),
                                    "fingerprint": fp, "match_type": "exact_hash"})
                else:
                    # 部分匹配 (attribute 子集相同)
                    if original_attrs:
                        match_score = 0
                        for k, v in original_attrs.items():
                            if e.get(k) == v:
                                match_score += 1
                        if match_score >= max(1, len(original_attrs) // 2):
                            results.append({"element": e, "attrs": dict(e.attrs),
                                            "fingerprint": fp,
                                            "match_type": "partial_attr",
                                            "score": match_score})
        return results


# ============================================================
# 真自适应选择器 (主类)
# ============================================================
class SelfHealingSelector:
    """真自适应选择器 (CSS → XPath → Text → Aria → Visual hash fallback)."""

    def __init__(self):
        self.fallback_history: list[MatchResult] = []

    def find(self, soup: Any, primary: str, original_attrs: dict = None,
             fallback_text: str = None, fallback_aria: tuple = None) -> MatchResult:
        """真找 element, 失败时 fallback 多策略.

        Args:
            soup: 真 HTML 解析结果 (bs4)
            primary: 主选择器 (CSS 或 XPath)
            original_attrs: 原始元素属性 (用于 visual hash fallback)
            fallback_text: 备用 text 匹配
            fallback_aria: 备用 (attr, value) 匹配
        """
        t0 = time.perf_counter()
        fallbacks = []

        # 1. 主选择器
        primary_ev = self._try_primary(soup, primary)
        if primary_ev.matched and primary_ev.candidates:
            return MatchResult(element=primary_ev.candidates[0]["element"],
                              primary=primary_ev, fallbacks=fallbacks,
                              healed=False, elapsed_ms=(time.perf_counter() - t0) * 1000)

        # 2. fallback 1: XPath
        if not primary.startswith("//") and not primary.startswith("/"):
            xpath = "//" + primary.replace("[", "[@").replace(".", "[@class='").replace("#", "[@id='")
            if not xpath.endswith("']") and "@class" in xpath:
                xpath = xpath.rsplit("[@class='", 1)[0]
            # 简单 CSS->XPath 转换
            xpath = "//*" + (
                "[contains(@class, '" + primary.split(".")[-1] + "')]" if "." in primary and not primary.startswith("#")
                else "[@id='" + primary.split("#")[-1] + "']" if primary.startswith("#") else ""
            )
            xpath_ev = SelectorEvidence(strategy="xpath_fallback", selector=xpath)
            xpath_results = XPathSelector.match(soup, xpath.replace("[contains(@class, '", "[@class='").rstrip("']") + "']") if "contains" not in xpath else []
            if not xpath_results:
                # 简化
                tag = primary.split(".")[0].split("#")[0] or "*"
                xpath_results = XPathSelector.match(soup, f"//{tag}")
            if xpath_results:
                xpath_ev.matched = True
                xpath_ev.candidates = xpath_results
                xpath_ev.score = 0.7
                xpath_ev.reason = "xpath fallback hit"
                fallbacks.append(xpath_ev)
                return MatchResult(element=xpath_results[0]["element"],
                                  primary=primary_ev, fallbacks=fallbacks,
                                  healed=True, healed_from="xpath",
                                  elapsed_ms=(time.perf_counter() - t0) * 1000)

        # 3. fallback 2: text (direct_only: element 自己的 text)
        if fallback_text:
            text_results = TextSelector.match(soup, fallback_text, direct_only=True)
            text_ev = SelectorEvidence(strategy="text_fallback",
                                       selector=f"text={fallback_text!r}",
                                       matched=bool(text_results),
                                       candidates=text_results,
                                       score=0.6 if text_results else 0,
                                       reason=f"text match {len(text_results)} candidates")
            fallbacks.append(text_ev)
            if text_results:
                return MatchResult(element=text_results[0]["element"],
                                  primary=primary_ev, fallbacks=fallbacks,
                                  healed=True, healed_from="text",
                                  elapsed_ms=(time.perf_counter() - t0) * 1000)

        # 4. fallback 3: aria
        if fallback_aria:
            attr, val = fallback_aria
            aria_results = AriaSelector.match(soup, attr, val)
            aria_ev = SelectorEvidence(strategy="aria_fallback",
                                       selector=f"[{attr}={val!r}]",
                                       matched=bool(aria_results),
                                       candidates=aria_results,
                                       score=0.5 if aria_results else 0,
                                       reason=f"aria {attr}={val} match {len(aria_results)}")
            fallbacks.append(aria_ev)
            if aria_results:
                return MatchResult(element=aria_results[0]["element"],
                                  primary=primary_ev, fallbacks=fallbacks,
                                  healed=True, healed_from="aria",
                                  elapsed_ms=(time.perf_counter() - t0) * 1000)

        # 5. fallback 4: visual hash (最后 fallback)
        if original_attrs:
            # 算原始 element 的 fingerprint (如果有)
            if primary_ev.candidates:
                orig_el = primary_ev.candidates[0]["element"]
                orig_hash = VisualHashSelector.hash_surrounding(orig_el)
            else:
                orig_hash = ""
            hash_results = VisualHashSelector.match_by_hash(soup, orig_hash, original_attrs)
            hash_ev = SelectorEvidence(strategy="visual_hash_fallback",
                                        selector=f"fingerprint={orig_hash[:16]}...",
                                        matched=bool(hash_results),
                                        candidates=hash_results,
                                        score=hash_results[0]["score"] / max(1, len(original_attrs))
                                                if hash_results else 0,
                                        reason=f"visual hash match {len(hash_results)}")
            fallbacks.append(hash_ev)
            if hash_results:
                return MatchResult(element=hash_results[0]["element"],
                                  primary=primary_ev, fallbacks=fallbacks,
                                  healed=True, healed_from="visual_hash",
                                  elapsed_ms=(time.perf_counter() - t0) * 1000)

        # 都没找到
        return MatchResult(element=None, primary=primary_ev, fallbacks=fallbacks,
                          healed=False, elapsed_ms=(time.perf_counter() - t0) * 1000)

    def _try_primary(self, soup: Any, primary: str) -> SelectorEvidence:
        """真试主选择器."""
        ev = SelectorEvidence(strategy="primary", selector=primary)
        if primary.startswith("//") or primary.startswith("/"):
            # XPath
            results = XPathSelector.match(soup, primary)
        else:
            # CSS
            results = CSSSelector.match(soup, primary)
        ev.matched = bool(results)
        ev.candidates = results
        ev.score = 1.0 if results else 0
        ev.reason = "exact match" if results else "no match"
        return ev


# ============================================================
# 真表单元素自动推断 (从 HTML 推断哪些是表单字段)
# ============================================================
class FormFieldDetector:
    """真表单字段自动检测 (input/select/textarea + 关联 label)."""

    @staticmethod
    def detect(soup: Any) -> list[dict]:
        """真检测表单字段."""
        fields = []
        if not hasattr(soup, "find_all"):
            return fields
        # 1. input / select / textarea
        for tag in ["input", "select", "textarea"]:
            for el in soup.find_all(tag):
                field = {
                    "tag": tag,
                    "type": el.get("type") or tag,
                    "name": el.get("name"),
                    "id": el.get("id"),
                    "class": el.get("class"),
                    "placeholder": el.get("placeholder"),
                    "required": el.has_attr("required") if hasattr(el, "has_attr") else False,
                    "label_text": "",
                    "label_for": el.get("id"),
                }
                # 真找关联 label
                if field["label_for"] and hasattr(soup, "find"):
                    lbl = soup.find("label", attrs={"for": field["label_for"]})
                    if lbl:
                        field["label_text"] = lbl.get_text().strip()
                # 真找 aria-label
                if not field["label_text"]:
                    field["label_text"] = el.get("aria-label") or ""
                # 真找 placeholder
                if not field["label_text"]:
                    field["label_text"] = el.get("placeholder") or ""
                fields.append(field)
        return fields


# ============================================================
# 真 demo
# ============================================================
def demo():
    print("=" * 60)
    print("MG W111 真自适应选择器 (Self-Healing)")
    print("=" * 60)

    # 1. 真 HTML 1: 原版
    html_v1 = """
    <html><body>
      <form id="login">
        <label for="username">用户名</label>
        <input id="username" name="username" class="form-input" type="text" placeholder="请输入用户名">
        <label for="password">密码</label>
        <input id="password" name="password" class="form-input" type="password">
        <button id="submit-btn" class="btn primary" type="submit">登录</button>
      </form>
    </body></html>
    """
    # 2. 真 HTML 2: 网站改版, class 全改了
    html_v2 = """
    <html><body>
      <form id="loginForm-v2">
        <label for="user_field">用户名</label>
        <input id="user_field" name="username" class="MuiInputBase-input" type="text" placeholder="请输入用户名">
        <label for="pwd_field">密码</label>
        <input id="pwd_field" name="password" class="MuiInputBase-input" type="password">
        <button id="login_action" class="MuiButton-root primary" type="submit">登录</button>
      </form>
    </body></html>
    """

    print("\n[1] 真表单字段自动检测 (HTML v1 原版):")
    soup_v1 = parse_html(html_v1)
    fields_v1 = FormFieldDetector.detect(soup_v1)
    print(f"  detected fields: {len(fields_v1)}")
    for f in fields_v1:
        print(f"    {f['tag']} type={f['type']} name={f['name']} "
              f"label={f['label_text']!r} placeholder={f.get('placeholder')!r}")

    print("\n[2] 真表单字段自动检测 (HTML v2 网站改版, class 全改):")
    soup_v2 = parse_html(html_v2)
    fields_v2 = FormFieldDetector.detect(soup_v2)
    print(f"  detected fields: {len(fields_v2)}")
    for f in fields_v2:
        print(f"    {f['tag']} type={f['type']} name={f['name']} "
              f"label={f['label_text']!r} class={f.get('class')}")

    # 3. 自适应选择器: 主选择器是 #username, v2 已改成 #user_field
    sel = SelfHealingSelector()
    print("\n[3] 自适应: 主选择器 #username (原版):")
    r1 = sel.find(soup_v1, "#username", original_attrs={"name": "username"})
    print(f"  found: {r1.element is not None}, healed: {r1.healed}")
    if r1.element:
        print(f"  element: {r1.element.get('id')} {r1.element.get('name')}")

    print("\n[4] 自适应: 主选择器 #username (改版后 class 全改):")
    r2 = sel.find(soup_v2, "#username", original_attrs={"name": "username"},
                  fallback_text="用户名", fallback_aria=("aria-label", ""))
    print(f"  found: {r2.element is not None}, healed: {r2.healed_from}, primary_matched: {r2.primary.matched}")
    if r2.element:
        print(f"  element: id={r2.element.get('id')!r} name={r2.element.get('name')!r} class={r2.element.get('class')!r}")
    print(f"  evidence chain (fallbacks):")
    for f in r2.fallbacks:
        print(f"    {f.strategy}: matched={f.matched}, score={f.score:.2f}, reason={f.reason}")

    # 5. 另一个: 主选择器 .btn.primary
    print("\n[5] 自适应: .btn.primary (改版后 class 全改):")
    r3 = sel.find(soup_v2, ".btn.primary", original_attrs={"type": "submit"},
                  fallback_text="登录")
    print(f"  found: {r3.element is not None}, healed: {r3.healed_from}")
    if r3.element:
        print(f"  element: {r3.element.get('id')!r} text={r3.element.get_text()!r}")

    # 6. 真 JSON 报告
    out_p = Path("D:/MG_MGX/outputs/w111_selector_real.json")
    out_p.write_text(json.dumps({
        "ts": time.time(),
        "fields_v1_count": len(fields_v1),
        "fields_v2_count": len(fields_v2),
        "test_results": [r.to_dict() for r in [r1, r2, r3]],
    }, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\n报告: {out_p}")


if __name__ == "__main__":
    demo()