"""
MG 代码智能工具集
提供代码编辑、项目结构分析、内容搜索等能力
对标 Claude CLI 的代码操作能力
"""
import os
import re
import json
import difflib
import logging
from pathlib import Path
from typing import List, Dict, Tuple, Optional

logger = logging.getLogger("mg.tools.code")

# ============================================================
# 工具注册入口
# ============================================================

def register_tools(agent):
    """注册代码智能工具到 Agent"""
    # 延迟导入避免循环导入
    from mg.agent import Tool

    # === 文件读取增强 ===
    agent.register_tool(Tool(
        name="view",
        description="查看文件内容（支持分页和行号范围）或目录树（支持递归）",
        parameters={
            "path": {"type": "string", "description": "文件或目录路径"},
            "offset": {"type": "integer", "description": "文件读取起始行号(1-based), 默认1", "default": 1},
            "limit": {"type": "integer", "description": "读取最大行数, 默认100", "default": 100},
            "recursive": {"type": "boolean", "description": "目录模式下是否递归, 默认False", "default": False},
            "depth": {"type": "integer", "description": "递归深度限制, 默认3", "default": 3},
        },
        function=_view,
        group="knowledge",
    ))

    # === 代码编辑: 搜索替换 ===
    agent.register_tool(Tool(
        name="edit_file",
        description="精确编辑文件: 搜索旧文本并替换为新文本。要求旧文本必须完全匹配",
        parameters={
            "path": {"type": "string", "description": "文件路径"},
            "old_text": {"type": "string", "description": "要替换的旧文本(必须完全匹配, 包括缩进和换行)"},
            "new_text": {"type": "string", "description": "新文本"},
            "occurrence": {"type": "integer", "description": "替换第几次出现, 0=全部替换, 默认1", "default": 1},
        },
        function=_edit_file,
        require_confirmation=True,
        group="action",
    ))

    # === 代码编辑: 行级插入 ===
    agent.register_tool(Tool(
        name="insert_lines",
        description="在文件指定行号后插入新行",
        parameters={
            "path": {"type": "string", "description": "文件路径"},
            "after_line": {"type": "integer", "description": "在哪一行之后插入(0=文件开头)"},
            "content": {"type": "string", "description": "要插入的内容"},
        },
        function=_insert_lines,
        require_confirmation=True,
        group="action",
    ))

    # === 代码编辑: 行级删除 ===
    agent.register_tool(Tool(
        name="delete_lines",
        description="删除文件指定范围的行",
        parameters={
            "path": {"type": "string", "description": "文件路径"},
            "start_line": {"type": "integer", "description": "起始行号(1-based)"},
            "end_line": {"type": "integer", "description": "结束行号(包含), 默认=start_line", "default": -1},
        },
        function=_delete_lines,
        require_confirmation=True,
        group="action",
    ))

    # === 内容搜索: grep ===
    agent.register_tool(Tool(
        name="grep",
        description="在文件中搜索文本内容(类似grep). 支持正则表达式",
        parameters={
            "pattern": {"type": "string", "description": "搜索模式(正则表达式)"},
            "path": {"type": "string", "description": "文件或目录路径", "default": "."},
            "file_pattern": {"type": "string", "description": "文件过滤模式, 如 '*.py'", "default": "*"},
            "case_sensitive": {"type": "boolean", "description": "是否区分大小写, 默认False", "default": False},
        },
        function=_grep_search,
        group="knowledge",
    ))

    # === Git 状态 ===
    agent.register_tool(Tool(
        name="git_status",
        description="查看git仓库状态: 修改/新增/删除的文件列表",
        parameters={
            "path": {"type": "string", "description": "git仓库路径, 默认当前目录", "default": "."},
        },
        function=_git_status,
        group="knowledge",
    ))

    # === Git Diff ===
    agent.register_tool(Tool(
        name="git_diff",
        description="查看git改动内容",
        parameters={
            "path": {"type": "string", "description": "文件路径或目录, 默认全部", "default": "."},
            "staged": {"type": "boolean", "description": "是否只看staged改动, 默认False", "default": False},
        },
        function=_git_diff,
        group="knowledge",
    ))

    # === 文件信息 ===
    agent.register_tool(Tool(
        name="file_info",
        description="获取文件详细信息: 大小、行数、修改时间等",
        parameters={
            "path": {"type": "string", "description": "文件路径"},
        },
        function=_file_info,
        group="knowledge",
    ))


# ============================================================
# 工具实现
# ============================================================

def _normalize_path(path: str) -> str:
    """路径规范化"""
    path = os.path.expanduser(path)
    return os.path.normpath(path)


def _view(path: str, offset: int = 1, limit: int = 100, recursive: bool = False, depth: int = 3) -> str:
    """查看文件或目录"""
    path = _normalize_path(path)

    if not os.path.exists(path):
        return f"路径不存在: {path}"

    if os.path.isfile(path):
        return _view_file(path, offset, limit)
    else:
        return _view_directory(path, recursive, depth)


def _view_file(path: str, offset: int = 1, limit: int = 100) -> str:
    """查看文件内容，带行号和分页"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as e:
        return f"读取失败: {e}"

    total_lines = len(lines)

    # 转换到0-based索引
    start_idx = max(0, offset - 1)
    end_idx = min(total_lines, start_idx + limit)

    if start_idx >= total_lines:
        return f"文件共 {total_lines} 行，请求的偏移 {offset} 超出范围"

    # 构建输出行号对齐
    line_num_width = len(str(end_idx))
    result_lines = [f"文件: {path} ({total_lines} 行) | 显示 {start_idx+1}-{end_idx} 行"]
    result_lines.append("=" * 50)

    for i in range(start_idx, end_idx):
        line = lines[i].rstrip("\n\r")
        line_num = str(i + 1).rjust(line_num_width)
        result_lines.append(f"{line_num} | {line}")

    # 提示是否还有更多
    if end_idx < total_lines:
        result_lines.append(f"\n... ({total_lines - end_idx} 行未显示, 使用 offset={end_idx+1} 查看下一页)")

    return "\n".join(result_lines)


def _view_directory(path: str, recursive: bool, max_depth: int) -> str:
    """查看目录结构，支持递归"""
    lines = [f"目录: {path}", "=" * 50]

    def _build_tree(current_path: str, prefix: str = "", depth: int = 0) -> List[str]:
        if depth > max_depth:
            return [f"{prefix}... (已达到最大深度 {max_depth})"]

        try:
            entries = sorted(os.listdir(current_path))
        except PermissionError:
            return [f"{prefix}[权限不足]"]

        result = []
        # 目录在前，文件在后
        dirs = [e for e in entries if os.path.isdir(os.path.join(current_path, e))]
        files = [e for e in entries if os.path.isfile(os.path.join(current_path, e))]

        # 过滤隐藏文件（可选，但默认保留）
        all_items = dirs + files

        for i, entry in enumerate(all_items):
            is_last = (i == len(all_items) - 1)
            connector = "└── " if is_last else "├── "
            child_prefix = "    " if is_last else "│   "

            full = os.path.join(current_path, entry)
            if os.path.isdir(full):
                result.append(f"{prefix}{connector}📁 {entry}/")
                if recursive:
                    result.extend(_build_tree(full, prefix + child_prefix, depth + 1))
            else:
                # 显示文件大小
                try:
                    size = os.path.getsize(full)
                    size_str = _format_size(size)
                except OSError:
                    size_str = "?"
                result.append(f"{prefix}{connector}📄 {entry} ({size_str})")

        return result

    lines.extend(_build_tree(path, depth=0))
    return "\n".join(lines)


def _format_size(size: int) -> str:
    """格式化文件大小"""
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def _edit_file(path: str, old_text: str, new_text: str, occurrence: int = 1) -> str:
    """精确搜索替换编辑"""
    path = _normalize_path(path)

    if not os.path.exists(path):
        return f"文件不存在: {path}"

    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        return f"读取失败: {e}"

    # 检查旧文本是否存在
    count = content.count(old_text)
    if count == 0:
        # 尝试模糊匹配提示
        return _fuzzy_match_hint(path, content, old_text)

    if occurrence == 0:
        # 全部替换
        new_content = content.replace(old_text, new_text)
        replaced_count = count
    else:
        # 替换指定出现次数
        if occurrence > count:
            return f"旧文本只出现 {count} 次，无法替换第 {occurrence} 次"

        parts = content.split(old_text)
        new_parts = []
        replaced = 0
        for i, part in enumerate(parts):
            new_parts.append(part)
            if i < len(parts) - 1:
                replaced += 1
                if replaced == occurrence:
                    new_parts.append(new_text)
                else:
                    new_parts.append(old_text)
        new_content = "".join(new_parts)
        replaced_count = 1

    # 生成diff预览
    diff = _generate_diff(path, content, new_content)

    # 执行写入
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_content)
    except Exception as e:
        return f"写入失败: {e}"

    total_replacements = occurrence if occurrence > 0 else count
    return f"✅ 已替换 {total_replacements} 处\n\n改动预览:\n{diff[:1500]}"


def _fuzzy_match_hint(path: str, content: str, old_text: str) -> str:
    """当精确匹配失败时，提供模糊匹配建议"""
    # 尝试去掉首尾空白后匹配
    stripped = old_text.strip()
    if stripped in content:
        return (
            f"❌ 精确匹配失败: 文件中没有完全匹配的文本\n"
            f"提示: 找到去掉首尾空白后的匹配。请确保 old_text 包含正确的缩进和换行。\n"
            f"匹配到的内容:\n{stripped[:200]}..."
        )

    # 尝试行级匹配
    lines = content.splitlines()
    for i, line in enumerate(lines):
        if stripped in line:
            return (
                f"❌ 精确匹配失败\n"
                f"提示: 在第 {i+1} 行找到部分匹配。请确保 old_text 完全匹配以下内容(包括缩进):\n"
                f"第{i+1}行: {line}"
            )

    return (
        f"❌ 精确匹配失败: 文件中没有匹配的文本\n"
        f"提示: 请先用 view 工具查看文件内容，确保 old_text 完全匹配。"
    )


def _generate_diff(path: str, old: str, new: str) -> str:
    """生成简单diff"""
    old_lines = old.splitlines(keepends=True)
    new_lines = new.splitlines(keepends=True)
    diff = list(difflib.unified_diff(old_lines, new_lines, fromfile=path, tofile=path, lineterm=""))
    return "".join(diff)


def _insert_lines(path: str, after_line: int, content: str) -> str:
    """在指定行后插入内容"""
    path = _normalize_path(path)

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as e:
        return f"读取失败: {e}"

    # 确保每行以换行结尾
    insert_lines = content.splitlines()
    insert_lines = [line + "\n" for line in insert_lines]

    insert_pos = after_line  # 0-based位置
    if insert_pos < 0:
        insert_pos = 0
    if insert_pos > len(lines):
        insert_pos = len(lines)

    new_lines = lines[:insert_pos] + insert_lines + lines[insert_pos:]

    try:
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
    except Exception as e:
        return f"写入失败: {e}"

    return f"✅ 已在第 {after_line} 行后插入 {len(insert_lines)} 行"


def _delete_lines(path: str, start_line: int, end_line: int = -1) -> str:
    """删除指定范围的行"""
    path = _normalize_path(path)

    if end_line < 0:
        end_line = start_line

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as e:
        return f"读取失败: {e}"

    total = len(lines)
    start_idx = max(0, start_line - 1)
    end_idx = min(total, end_line)

    if start_idx >= total:
        return f"起始行 {start_line} 超出文件范围(共 {total} 行)"

    deleted = lines[start_idx:end_idx]
    new_lines = lines[:start_idx] + lines[end_idx:]

    # 显示被删除的内容
    deleted_preview = "".join(deleted)[:500]

    try:
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
    except Exception as e:
        return f"写入失败: {e}"

    return f"✅ 已删除第 {start_line}-{end_line} 行 (共 {end_line - start_line + 1} 行)\n被删除内容预览:\n{deleted_preview}"


def _grep_search(pattern: str, path: str = ".", file_pattern: str = "*", case_sensitive: bool = False) -> str:
    """内容搜索，类似grep"""
    path = _normalize_path(path)

    flags = 0 if case_sensitive else re.IGNORECASE
    max_results = 30
    results = []
    total_matches = 0

    def _search_file(filepath: str) -> List[str]:
        """搜索单个文件"""
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except OSError:
            return []

        file_results = []
        for i, line in enumerate(lines):
            if re.search(pattern, line, flags):
                file_results.append((i + 1, line.rstrip("\n\r")))
        return file_results

    if os.path.isfile(path):
        # 搜索单个文件
        matches = _search_file(path)
        total_matches = len(matches)
        for line_num, line_text in matches[:max_results]:
            results.append(f"  {line_num}: {line_text[:120]}")
        header = f"文件: {path}"
    else:
        # 递归搜索目录
        import fnmatch
        for root, dirs, files in os.walk(path):
            # 跳过隐藏目录和常见非代码目录
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules", "venv", ".git")]

            for filename in files:
                if not fnmatch.fnmatch(filename, file_pattern):
                    continue

                filepath = os.path.join(root, filename)
                matches = _search_file(filepath)
                if matches:
                    total_matches += len(matches)
                    rel_path = os.path.relpath(filepath, path)
                    results.append(f"\n📄 {rel_path} ({len(matches)} 处匹配):")
                    for line_num, line_text in matches[:5]:  # 每文件最多显示5行
                        results.append(f"  {line_num}: {line_text[:120]}")

        header = f"目录: {path} | 模式: {pattern} | 文件过滤: {file_pattern}"

    if not results:
        return f"{header}\n未找到匹配 '{pattern}' 的内容"

    output = [header, "=" * 50]
    output.extend(results)
    if total_matches > max_results:
        output.append(f"\n... (共 {total_matches} 处匹配，只显示前 {max_results} 处)")

    return "\n".join(output)


def _git_status(path: str = ".") -> str:
    """查看git状态"""
    import subprocess
    path = _normalize_path(path)

    try:
        result = subprocess.run(
            ["git", "-C", path, "status", "--short"],
            capture_output=True, text=True, timeout=10, encoding="utf-8"
        )
        if result.returncode != 0:
            return f"git status 失败: {result.stderr}"

        output = result.stdout.strip()
        if not output:
            return "工作区干净，没有未提交的修改"

        lines = [f"Git 状态 ({path}):", "=" * 50]
        for line in output.splitlines():
            status = line[:2]
            filename = line[3:]
            status_map = {
                "M ": "📝 已修改",
                " M": "📝 已修改(未暂存)",
                "A ": "✨ 新增",
                "D ": "🗑️ 删除",
                "??": "❓ 未跟踪",
                "R ": "🔄 重命名",
            }
            status_desc = status_map.get(status, f"[{status}]")
            lines.append(f"{status_desc}: {filename}")

        return "\n".join(lines)
    except FileNotFoundError:
        return "未找到 git 命令"
    except Exception as e:
        return f"git status 错误: {e}"


def _git_diff(path: str = ".", staged: bool = False) -> str:
    """查看git diff"""
    import subprocess
    path = _normalize_path(path)

    cmd = ["git", "-C", path, "diff"]
    if staged:
        cmd.append("--staged")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15, encoding="utf-8")
        if result.returncode != 0:
            return f"git diff 失败: {result.stderr}"

        output = result.stdout.strip()
        if not output:
            mode = "staged" if staged else "unstaged"
            return f"没有 {mode} 的改动"

        # 截断输出
        lines = output.splitlines()
        if len(lines) > 100:
            output = "\n".join(lines[:100]) + f"\n\n... (共 {len(lines)} 行, 已截断)"

        return f"Git Diff ({'staged' if staged else 'unstaged'}):\n{'='*50}\n{output}"
    except FileNotFoundError:
        return "未找到 git 命令"
    except Exception as e:
        return f"git diff 错误: {e}"


def _file_info(path: str) -> str:
    """获取文件详细信息"""
    path = _normalize_path(path)

    if not os.path.exists(path):
        return f"路径不存在: {path}"

    try:
        stat = os.stat(path)
        size = stat.st_size
        mtime = stat.st_mtime

        info = [f"文件: {path}", "=" * 50]
        info.append(f"大小: {_format_size(size)} ({size} bytes)")
        info.append(f"修改时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(mtime))}")

        if os.path.isfile(path):
            # 统计行数
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    line_count = sum(1 for _ in f)
                info.append(f"行数: {line_count}")
            except OSError:
                pass

            # 文件类型
            ext = os.path.splitext(path)[1]
            if ext:
                info.append(f"扩展名: {ext}")

        return "\n".join(info)
    except Exception as e:
        return f"获取信息失败: {e}"
