"""数据分析 Workflow: csv_stats, data_viz, json_to_table, duplicate_finder, large_file_scanner, disk_analyzer, log_analyzer, csv_merge, excel_process, sqlite_query."""

# noqa: A-G01 (god module by design)

from mg.workflows.data import (
    csv_merge, csv_stats, data_viz, disk_analyzer, duplicate_finder,
    excel_process, json_to_table, large_file_scanner, log_analyzer,
    sqlite_query,
)
