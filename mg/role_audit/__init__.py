"""
Role audit re-export.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

from ._base import BaseFinding
from .r3_r6 import (
    BackendFinding, UXFinding, SREFinding,
    check_thread_safety, check_blocking_io, check_missing_timeout,
    check_console_log, check_no_loading_state, check_emoji_heavy,
    check_no_healthcheck,
)
from .r7_r10 import (
    SecFinding, DevExFinding, LSPFinding, MCPFinding,
    check_hardcoded_secret, check_sql_injection, check_path_traversal,
    check_no_pyproject, check_no_readme, check_no_changelog, check_no_lockfile,
    check_index_speed,
    check_mcp_schema,
)
from .r11_r15 import (
    EmbeddedFinding, A11yFinding, DataFinding, PerfFinding, I18nFinding,
    check_heavy_imports, check_offline_compat,
    check_image_alt, check_button_label,
    check_no_migration, check_db_no_backup,
    check_n_plus_one, check_string_concat_in_loop,
    check_unicode_in_user_string,
)
from .r16_r20 import (
    DocFinding, QAFinding, ComplianceFinding, SupportFinding, PMFinding,
    check_no_examples, check_no_faq,
    check_no_assertions,
    check_no_license, check_pii_collection,
    check_vague_error, check_no_issue_template,
    check_no_metrics, check_no_user_journey,
)

__all__ = [
    "BaseFinding",
    # R3
    "BackendFinding", "check_thread_safety", "check_blocking_io", "check_missing_timeout",
    # R4
    "UXFinding", "check_console_log", "check_no_loading_state", "check_emoji_heavy",
    # R5/R6
    "SREFinding", "check_no_healthcheck",
    # R7
    "SecFinding", "check_hardcoded_secret", "check_sql_injection", "check_path_traversal",
    # R8
    "DevExFinding", "check_no_pyproject", "check_no_readme", "check_no_changelog", "check_no_lockfile",
    # R9
    "LSPFinding", "check_index_speed",
    # R10
    "MCPFinding", "check_mcp_schema",
    # R11
    "EmbeddedFinding", "check_heavy_imports", "check_offline_compat",
    # R12
    "A11yFinding", "check_image_alt", "check_button_label",
    # R13
    "DataFinding", "check_no_migration", "check_db_no_backup",
    # R14
    "PerfFinding", "check_n_plus_one", "check_string_concat_in_loop",
    # R15
    "I18nFinding", "check_unicode_in_user_string",
    # R16
    "DocFinding", "check_no_examples", "check_no_faq",
    # R17
    "QAFinding", "check_no_assertions",
    # R18
    "ComplianceFinding", "check_no_license", "check_pii_collection",
    # R19
    "SupportFinding", "check_vague_error", "check_no_issue_template",
    # R20
    "PMFinding", "check_no_metrics", "check_no_user_journey",
]
