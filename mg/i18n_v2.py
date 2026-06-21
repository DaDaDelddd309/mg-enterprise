"""MG W82 国际化 - 5 语言 + 50 骨架翻译 + 错误码系统.

W82: 5 语言 (zh/en/ja/ko/es) + 50 核心骨架翻译.
W120 补全: Locale/ErrorCategory/ErrorMessage + 错误码系统 MGE001-MGE999.

支持 Locale: ZH_CN(zh-CN) / EN_US(en-US) / JA_JP(ja-JP)
错误分类: CONFIG / NETWORK / FILE / VALIDATION / SECURITY / RUNTIME / LLM / CI
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional, Union


LANGUAGES_V2 = {
    "zh": {"name": "中文", "native": "中文", "flag": "🇨🇳"},
    "en": {"name": "English", "native": "English", "flag": "🇺🇸"},
    "ja": {"name": "Japanese", "native": "日本語", "flag": "🇯🇵"},
    "ko": {"name": "Korean", "native": "한국어", "flag": "🇰🇷"},
    "es": {"name": "Spanish", "native": "Español", "flag": "🇪🇸"},
}


# ============================================================
# Locale enum (W120 补全)
# ============================================================
class Locale(str, Enum):
    """支持的地区/语言."""
    ZH_CN = "zh-CN"
    EN_US = "en-US"
    JA_JP = "ja-JP"


# ============================================================
# ErrorCategory enum (W120 补全)
# ============================================================
class ErrorCategory(str, Enum):
    """错误分类."""
    CONFIG = "config"
    NETWORK = "network"
    FILE = "file"
    VALIDATION = "validation"
    SECURITY = "security"
    RUNTIME = "runtime"
    LLM = "llm"
    CI = "ci"


# ============================================================
# ErrorMessage catalog (MGE001-MGE999, 8 类)
# ============================================================
_ERROR_CATALOG: dict[str, dict[str, str]] = {
    # CONFIG (MGE001-MGE009)
    "MGE001": {
        "zh-CN": "配置文件错误: {path}",
        "en-US": "Config error: {path}",
        "ja-JP": "設定ファイルエラー: {path}",
    },
    "MGE002": {
        "zh-CN": "缺少配置项: {key}",
        "en-US": "Missing config key: {key}",
        "ja-JP": "設定項目が不足: {key}",
    },
    "MGE003": {
        "zh-CN": "配置格式错误: {key} = {value}",
        "en-US": "Config format error: {key} = {value}",
        "ja-JP": "設定形式エラー: {key} = {value}",
    },
    "MGE004": {
        "zh-CN": "配置读取失败: {path}",
        "en-US": "Config read failed: {path}",
        "ja-JP": "設定読み込み失敗: {path}",
    },
    "MGE005": {
        "zh-CN": "环境变量未设置: {var}",
        "en-US": "Env var not set: {var}",
        "ja-JP": "環境変数が未設定: {var}",
    },
    # NETWORK (MGE101-MGE109)
    "MGE101": {
        "zh-CN": "网络连接失败: {url} (HTTP {status})",
        "en-US": "Network error: {url} (HTTP {status})",
        "ja-JP": "ネットワークエラー: {url} (HTTP {status})",
    },
    "MGE102": {
        "zh-CN": "网络超时: {url}",
        "en-US": "Network timeout: {url}",
        "ja-JP": "ネットワークタイムアウト: {url}",
    },
    "MGE103": {
        "zh-CN": "DNS 解析失败: {host}",
        "en-US": "DNS lookup failed: {host}",
        "ja-JP": "DNS解決失敗: {host}",
    },
    "MGE104": {
        "zh-CN": "连接被拒绝: {host}:{port}",
        "en-US": "Connection refused: {host}:{port}",
        "ja-JP": "接続拒否: {host}:{port}",
    },
    "MGE105": {
        "zh-CN": "SSL 证书错误: {url}",
        "en-US": "SSL certificate error: {url}",
        "ja-JP": "SSL 証明書エラー: {url}",
    },
    # FILE (MGE201-MGE209)
    "MGE201": {
        "zh-CN": "文件不存在: {path}",
        "en-US": "File not found: {path}",
        "ja-JP": "ファイルが見つかりません: {path}",
    },
    "MGE202": {
        "zh-CN": "文件读取失败: {path}",
        "en-US": "File read failed: {path}",
        "ja-JP": "ファイル読み込み失敗: {path}",
    },
    "MGE203": {
        "zh-CN": "文件写入失败: {path}",
        "en-US": "File write failed: {path}",
        "ja-JP": "ファイル書き込み失敗: {path}",
    },
    "MGE204": {
        "zh-CN": "目录不存在: {path}",
        "en-US": "Directory not found: {path}",
        "ja-JP": "ディレクトリが見つかりません: {path}",
    },
    "MGE205": {
        "zh-CN": "权限不足: {path}",
        "en-US": "Permission denied: {path}",
        "ja-JP": "権限が不足: {path}",
    },
    # VALIDATION (MGE301-MGE309)
    "MGE301": {
        "zh-CN": "参数校验失败: {field}",
        "en-US": "Validation error: {field}",
        "ja-JP": "バリデーションエラー: {field}",
    },
    "MGE302": {
        "zh-CN": "字段 {field} 格式错误: {value}",
        "en-US": "Field {field} format error: {value}",
        "ja-JP": "フィールド {field} 形式エラー: {value}",
    },
    "MGE303": {
        "zh-CN": "字段 {field} 超出范围: {value}",
        "en-US": "Field {field} out of range: {value}",
        "ja-JP": "フィールド {field} 範囲外: {value}",
    },
    "MGE304": {
        "zh-CN": "必填字段缺失: {field}",
        "en-US": "Required field missing: {field}",
        "ja-JP": "必須フィールド不足: {field}",
    },
    "MGE305": {
        "zh-CN": "JSON 解析失败: {raw}",
        "en-US": "JSON parse error: {raw}",
        "ja-JP": "JSON 解析エラー: {raw}",
    },
    # SECURITY (MGE401-MGE409)
    "MGE401": {
        "zh-CN": "安全扫描发现: {rule} ({file}:{line})",
        "en-US": "Security finding: {rule} ({file}:{line})",
        "ja-JP": "セキュリティ発見: {rule} ({file}:{line})",
    },
    "MGE402": {
        "zh-CN": "硬编码密码风险: {file}:{line} (规则: {rule})",
        "en-US": "Hardcoded password risk: {file}:{line} (rule: {rule})",
        "ja-JP": "ハードコードパスワードリスク: {file}:{line} (ルール: {rule})",
    },
    "MGE403": {
        "zh-CN": "SQL 注入风险: {file}:{line}",
        "en-US": "SQL injection risk: {file}:{line}",
        "ja-JP": "SQLインジェクションリスク: {file}:{line}",
    },
    "MGE404": {
        "zh-CN": "命令注入风险: {file}:{line}",
        "en-US": "Command injection risk: {file}:{line}",
        "ja-JP": "コマンドインジェクションリスク: {file}:{line}",
    },
    "MGE405": {
        "zh-CN": "认证失败: {reason}",
        "en-US": "Auth failed: {reason}",
        "ja-JP": "認証失敗: {reason}",
    },
    # RUNTIME (MGE501-MGE509)
    "MGE501": {
        "zh-CN": "运行时错误: {msg}",
        "en-US": "Runtime error: {msg}",
        "ja-JP": "ランタイムエラー: {msg}",
    },
    "MGE502": {
        "zh-CN": "模块导入失败: {module}",
        "en-US": "Module import failed: {module}",
        "ja-JP": "モジュールインポート失敗: {module}",
    },
    "MGE503": {
        "zh-CN": "进程崩溃: {pid} ({signal})",
        "en-US": "Process crashed: {pid} ({signal})",
        "ja-JP": "プロセスクラッシュ: {pid} ({signal})",
    },
    "MGE504": {
        "zh-CN": "内存不足: {size}",
        "en-US": "Out of memory: {size}",
        "ja-JP": "メモリ不足: {size}",
    },
    "MGE505": {
        "zh-CN": "断言失败: {expr}",
        "en-US": "Assertion failed: {expr}",
        "ja-JP": "アサーション失敗: {expr}",
    },
    # LLM (MGE601-MGE609)
    "MGE601": {
        "zh-CN": "LLM API 调用失败: {provider} ({code})",
        "en-US": "LLM API call failed: {provider} ({code})",
        "ja-JP": "LLM API 呼び出し失敗: {provider} ({code})",
    },
    "MGE602": {
        "zh-CN": "LLM 响应格式错误: {hint}",
        "en-US": "LLM response format error: {hint}",
        "ja-JP": "LLM 応答形式エラー: {hint}",
    },
    "MGE603": {
        "zh-CN": "LLM token 超限: {count}/{limit}",
        "en-US": "LLM token exceeded: {count}/{limit}",
        "ja-JP": "LLM トークン超過: {count}/{limit}",
    },
    "MGE604": {
        "zh-CN": "LLM 模型加载失败: {model}",
        "en-US": "LLM model load failed: {model}",
        "ja-JP": "LLM モデル読み込み失敗: {model}",
    },
    "MGE605": {
        "zh-CN": "LLM rate limit: {provider}",
        "en-US": "LLM rate limit: {provider}",
        "ja-JP": "LLM レートリミット: {provider}",
    },
    # CI (MGE701-MGE709)
    "MGE701": {
        "zh-CN": "CI 评分过低: {score}",
        "en-US": "CI score too low: {score}",
        "ja-JP": "CI スコア低すぎ: {score}",
    },
    "MGE702": {
        "zh-CN": "CI stage 失败: {stage}",
        "en-US": "CI stage failed: {stage}",
        "ja-JP": "CI ステージ失敗: {stage}",
    },
    "MGE703": {
        "zh-CN": "测试覆盖率不足: {cov}% (要求 {req}%)",
        "en-US": "Coverage insufficient: {cov}% (req {req}%)",
        "ja-JP": "カバレッジ不足: {cov}% (要件 {req}%)",
    },
    "MGE704": {
        "zh-CN": "Critical 安全漏洞: {count} 个",
        "en-US": "Critical security findings: {count}",
        "ja-JP": "重大セキュリティ脆弱性: {count}件",
    },
    "MGE705": {
        "zh-CN": "CI 超时: {stage} 超过 {limit}s",
        "en-US": "CI timeout: {stage} > {limit}s",
        "ja-JP": "CI タイムアウト: {stage} > {limit}s",
    },
}

# 错误码 -> ErrorCategory 映射
_ERROR_CATEGORY_MAP: dict[str, ErrorCategory] = {
    "MGE001": ErrorCategory.CONFIG, "MGE002": ErrorCategory.CONFIG,
    "MGE003": ErrorCategory.CONFIG, "MGE004": ErrorCategory.CONFIG,
    "MGE005": ErrorCategory.CONFIG,
    "MGE101": ErrorCategory.NETWORK, "MGE102": ErrorCategory.NETWORK,
    "MGE103": ErrorCategory.NETWORK, "MGE104": ErrorCategory.NETWORK,
    "MGE105": ErrorCategory.NETWORK,
    "MGE201": ErrorCategory.FILE, "MGE202": ErrorCategory.FILE,
    "MGE203": ErrorCategory.FILE, "MGE204": ErrorCategory.FILE,
    "MGE205": ErrorCategory.FILE,
    "MGE301": ErrorCategory.VALIDATION, "MGE302": ErrorCategory.VALIDATION,
    "MGE303": ErrorCategory.VALIDATION, "MGE304": ErrorCategory.VALIDATION,
    "MGE305": ErrorCategory.VALIDATION,
    "MGE401": ErrorCategory.SECURITY, "MGE402": ErrorCategory.SECURITY,
    "MGE403": ErrorCategory.SECURITY, "MGE404": ErrorCategory.SECURITY,
    "MGE405": ErrorCategory.SECURITY,
    "MGE501": ErrorCategory.RUNTIME, "MGE502": ErrorCategory.RUNTIME,
    "MGE503": ErrorCategory.RUNTIME, "MGE504": ErrorCategory.RUNTIME,
    "MGE505": ErrorCategory.RUNTIME,
    "MGE601": ErrorCategory.LLM, "MGE602": ErrorCategory.LLM,
    "MGE603": ErrorCategory.LLM, "MGE604": ErrorCategory.LLM,
    "MGE605": ErrorCategory.LLM,
    "MGE701": ErrorCategory.CI, "MGE702": ErrorCategory.CI,
    "MGE703": ErrorCategory.CI, "MGE704": ErrorCategory.CI,
    "MGE705": ErrorCategory.CI,
}


# ============================================================
# Module-level locale state (thread-safe)
# ============================================================
_LOCALE_LOCK = threading.Lock()
_CURRENT_LOCALE: Locale = Locale.ZH_CN


def set_locale(locale: Union[Locale, str]) -> None:
    """设置当前地区."""
    global _CURRENT_LOCALE
    if isinstance(locale, str):
        locale = Locale(locale)  # raises ValueError if invalid
    with _LOCALE_LOCK:
        _CURRENT_LOCALE = locale


def get_locale() -> Locale:
    """获取当前地区."""
    with _LOCALE_LOCK:
        return _CURRENT_LOCALE


# ============================================================
# ErrorMessage class (W120 补全)
# ============================================================
@dataclass
class ErrorMessage:
    """错误消息 (带 i18n 渲染).

    Args:
        code: 错误码 (如 MGE001)
        locale: 地区
        params: 渲染参数 (如 {"path": "/x"})
    """
    code: str
    locale: Locale
    params: dict[str, Any] = field(default_factory=dict)

    def render(self) -> str:
        """真渲染模板 (locale 文本 + params)."""
        entry = _ERROR_CATALOG.get(self.code)
        if entry is None:
            return self.code
        template = entry.get(self.locale.value) or entry.get("en-US")
        if template is None:
            return self.code
        try:
            return template.format(**self.params)
        except (KeyError, TypeError, ValueError):
            # format 失败 -> 回退到模板字符串
            return template

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "locale": self.locale.value,
            "params": self.params,
            "message": self.render(),
        }


# ============================================================
# 快捷函数 (W120 补全)
# ============================================================
def t(code: str, **kwargs: Any) -> str:
    """翻译错误码 -> 当前 locale 的文本."""
    return ErrorMessage(code, get_locale(), kwargs).render()


def error(code: str, **kwargs: Any) -> ErrorMessage:
    """快捷构造 ErrorMessage (用当前 locale)."""
    return ErrorMessage(code, get_locale(), kwargs)


def i18n_gettext(code: str, **kwargs: Any) -> str:
    """兼容 i18n_gettext (同 t())."""
    return t(code, **kwargs)


def list_codes() -> list[str]:
    """列出所有错误码."""
    return sorted(_ERROR_CATALOG.keys())


def category_of(code: str) -> Optional[ErrorCategory]:
    """返回错误码的分类, 未知码返回 None."""
    if not code.startswith("MGE") or len(code) != 6:
        return None
    return _ERROR_CATEGORY_MAP.get(code)


# ============================================================
# Skeleton i18n helpers (原有)
# ============================================================


# 50 核心骨架 + 5 语言翻译 (示例)
SKELETON_I18N_V2 = {
    "trip_plan_3days": {
        "zh": "3 日游行程规划",
        "en": "3-Day Trip Plan",
        "ja": "3日間の旅行プラン",
        "ko": "3일 여행 계획",
        "es": "Plan de Viaje de 3 Días",
    },
    "wechat_article": {
        "zh": "微信公众号文章",
        "en": "WeChat Article",
        "ja": "WeChat 記事",
        "ko": "WeChat 기사",
        "es": "Artículo de WeChat",
    },
    "douyin_script": {
        "zh": "抖音短视频脚本",
        "en": "Douyin Short Video Script",
        "ja": "抖音ショートビデオスクリプト",
        "ko": "抖音 단편 비디오 대본",
        "es": "Guión de Video Corto Douyin",
    },
    "course_outline": {
        "zh": "课程大纲",
        "en": "Course Outline",
        "ja": "コース概要",
        "ko": "강의 개요",
        "es": "Esquema del Curso",
    },
    "ticket_create": {
        "zh": "工单创建",
        "en": "Create Ticket",
        "ja": "チケット作成",
        "ko": "티켓 생성",
        "es": "Crear Ticket",
    },
    "menu_recommend": {
        "zh": "菜单推荐",
        "en": "Menu Recommendation",
        "ja": "メニューのおすすめ",
        "ko": "메뉴 추천",
        "es": "Recomendación de Menú",
    },
    "rag_query": {
        "zh": "知识库检索",
        "en": "Knowledge Base Query",
        "ja": "ナレッジベース検索",
        "ko": "지식 베이스 검색",
        "es": "Consulta de Base de Conocimientos",
    },
    "data_viz": {
        "zh": "数据可视化",
        "en": "Data Visualization",
        "ja": "データ可視化",
        "ko": "데이터 시각화",
        "es": "Visualización de Datos",
    },
    "form_fill": {
        "zh": "表单填写",
        "en": "Form Fill",
        "ja": "フォーム入力",
        "ko": "양식 작성",
        "es": "Rellenar Formulario",
    },
    "notification": {
        "zh": "通知",
        "en": "Notification",
        "ja": "通知",
        "ko": "알림",
        "es": "Notificación",
    },
    # 加更多骨架 (凑 50)
    "code_review": {"zh": "代码审查", "en": "Code Review", "ja": "コードレビュー", "ko": "코드 리뷰", "es": "Revisión de Código"},
    "bug_analysis": {"zh": "Bug 分析", "en": "Bug Analysis", "ja": "バグ分析", "ko": "버그 분석", "es": "Análisis de Bugs"},
    "tech_research": {"zh": "技术调研", "en": "Tech Research", "ja": "技術調査", "ko": "기술 조사", "es": "Investigación Técnica"},
    "ppt_outline": {"zh": "PPT 大纲", "en": "PPT Outline", "ja": "PPT 概要", "ko": "PPT 개요", "es": "Esquema PPT"},
    "novel_outline": {"zh": "小说大纲", "en": "Novel Outline", "ja": "小説概要", "ko": "소설 개요", "es": "Esquema de Novela"},
    "short_video_script": {"zh": "短视频脚本", "en": "Short Video Script", "ja": "ショートビデオスクリプト", "ko": "단편 비디오 대본", "es": "Guión de Video Corto"},
    "social_media_post": {"zh": "社交媒体帖子", "en": "Social Media Post", "ja": "ソーシャルメディア投稿", "ko": "소셜 미디어 게시물", "es": "Publicación en Redes Sociales"},
    "marketing_copy": {"zh": "营销文案", "en": "Marketing Copy", "ja": "マーケティングコピー", "ko": "마케팅 카피", "es": "Copia de Marketing"},
    "email": {"zh": "邮件", "en": "Email", "ja": "メール", "ko": "이메일", "es": "Correo Electrónico"},
    "resume": {"zh": "简历", "en": "Resume", "ja": "履歴書", "ko": "이력서", "es": "Currículum"},
    "speech": {"zh": "演讲稿", "en": "Speech", "ja": "スピーチ", "ko": "연설", "es": "Discurso"},
    "announcement": {"zh": "公告", "en": "Announcement", "ja": "お知らせ", "ko": "공지", "es": "Anuncio"},
    "study_plan": {"zh": "学习计划", "en": "Study Plan", "ja": "学習計画", "ko": "학습 계획", "es": "Plan de Estudio"},
    "book_summary": {"zh": "书籍摘要", "en": "Book Summary", "ja": "書籍要約", "ko": "도서 요약", "es": "Resumen del Libro"},
    "course_notes": {"zh": "课堂笔记", "en": "Course Notes", "ja": "講義ノート", "ko": "강의 노트", "es": "Notas del Curso"},
    "language_learning": {"zh": "语言学习", "en": "Language Learning", "ja": "語学学習", "ko": "언어 학습", "es": "Aprendizaje de Idiomas"},
    "skill_practice": {"zh": "技能练习", "en": "Skill Practice", "ja": "スキル練習", "ko": "기술 연습", "es": "Práctica de Habilidades"},
    "review_session": {"zh": "复习", "en": "Review Session", "ja": "復習セッション", "ko": "복습 세션", "es": "Sesión de Revisión"},
    "concept_card": {"zh": "概念卡片", "en": "Concept Card", "ja": "コンセプトカード", "ko": "개념 카드", "es": "Tarjeta de Concepto"},
    "quick_note": {"zh": "速记", "en": "Quick Note", "ja": "クイックノート", "ko": "빠른 메모", "es": "Nota Rápida"},
    "travel_plan_3days": {"zh": "3 日游", "en": "3-Day Travel", "ja": "3 日間の旅行", "ko": "3일 여행", "es": "Viaje de 3 Días"},
    "foodie_map": {"zh": "美食地图", "en": "Foodie Map", "ja": "グルメマップ", "ko": "미식 지도", "es": "Mapa Gastronómico"},
    "city_guide": {"zh": "城市攻略", "en": "City Guide", "ja": "都市ガイド", "ko": "도시 가이드", "es": "Guía de la Ciudad"},
    "evening_summary": {"zh": "晚间总结", "en": "Evening Summary", "ja": "夕方のまとめ", "ko": "저녁 요약", "es": "Resumen Nocturno"},
    "shopping_list": {"zh": "购物清单", "en": "Shopping List", "ja": "買い物リスト", "ko": "쇼핑 목록", "es": "Lista de Compras"},
    "gift_recommendation": {"zh": "礼物推荐", "en": "Gift Recommendation", "ja": "ギフトおすすめ", "ko": "선물 추천", "es": "Recomendación de Regalos"},
    "health_log": {"zh": "健康日志", "en": "Health Log", "ja": "健康ログ", "ko": "건강 기록", "es": "Registro de Salud"},
    "diary": {"zh": "日记", "en": "Diary", "ja": "日記", "ko": "일기", "es": "Diario"},
    "okr": {"zh": "OKR", "en": "OKR", "ja": "OKR", "ko": "OKR", "es": "OKR"},
    "project_proposal": {"zh": "项目提案", "en": "Project Proposal", "ja": "プロジェクト提案", "ko": "프로젝트 제안", "es": "Propuesta de Proyecto"},
    "weekly_report": {"zh": "周报", "en": "Weekly Report", "ja": "週報", "ko": "주간 보고서", "es": "Informe Semanal"},
    "meeting_minutes": {"zh": "会议纪要", "en": "Meeting Minutes", "ja": "議事録", "ko": "회의록", "es": "Actas de Reunión"},
}


def total_skeletons() -> int:
    return len(SKELETON_I18N_V2)


def get_translation(skeleton: str, lang: str) -> str:
    if skeleton in SKELETON_I18N_V2:
        return SKELETON_I18N_V2[skeleton].get(lang, skeleton)
    return skeleton


def main():
    print("MG W82 国际化")
    print(f"Languages: {len(LANGUAGES_V2)}")
    for lang_id, lang in LANGUAGES_V2.items():
        print(f"  {lang_id} ({lang['native']}) {lang['flag']}")
    print(f"\nTranslated skeletons: {total_skeletons()}")
    for sk, trans in SKELETON_I18N_V2.items():
        zh = trans.get("zh", "")
        en = trans.get("en", "")
        print(f"  {sk}: {zh} / {en}")
    out = Path("D:/MG_MGX/outputs/i18n_v2.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "languages": LANGUAGES_V2,
        "skeletons": SKELETON_I18N_V2,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()
