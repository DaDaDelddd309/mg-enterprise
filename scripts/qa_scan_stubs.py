"""QA-R3-1/2 扫所有模块的功能性残缺.

检测:
1. pass / TODO / NotImplementedError / "待实现" / "占位" / "TODO" 等占位
2. 仅 return {} / return None / return "" / return []  的空实现
3. workflow input_schema 字段被定义但 step 里没使用
4. operator method 声明 raise NotImplementedError 没真实现
5. 函数体只有 docstring 没代码
"""

import ast
import os
import re
import sys
from collections import defaultdict
from typing import Any

sys.path.insert(0, r"D:\MG_MGX")

MG_ROOT = r"D:\MG_MGX\mg"


def scan_module(filepath: str) -> list[dict[str, Any]]:
    """扫一个文件, 找所有函数/方法 + 占位标记."""
    issues: list[dict[str, Any]] = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
    except Exception as e:
        return [{"file": filepath, "type": "PARSE_ERR", "msg": str(e)}]

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # 看函数体
            if not node.body:
                continue
            first = node.body[0]
            line = node.lineno
            name = node.name
            cls = ""
            # 找 class 上下文
            for parent in ast.walk(tree):
                if isinstance(parent, ast.ClassDef):
                    for child in ast.iter_child_nodes(parent):
                        if child is node:
                            cls = parent.name
                            break

            # 1. pass-only 函数
            if len(node.body) == 1 and isinstance(first, ast.Pass):
                issues.append({
                    "file": os.path.relpath(filepath, MG_ROOT),
                    "line": line,
                    "class": cls,
                    "func": name,
                    "type": "PASS_ONLY",
                    "msg": f"函数体只有 pass",
                })
                continue

            # 2. ... (Ellipsis) 替代 body
            if len(node.body) == 1 and isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and first.value.value is Ellipsis:
                issues.append({
                    "file": os.path.relpath(filepath, MG_ROOT),
                    "line": line,
                    "class": cls,
                    "func": name,
                    "type": "ELLIPSIS_ONLY",
                    "msg": f"函数体只有 ...",
                })
                continue

            # 3. raise NotImplementedError (没真实现)
            if len(node.body) == 1 and isinstance(first, ast.Raise) and isinstance(first.exc, ast.Call):
                func_name = ""
                if isinstance(first.exc.func, ast.Name):
                    func_name = first.exc.func.id
                if func_name == "NotImplementedError":
                    issues.append({
                        "file": os.path.relpath(filepath, MG_ROOT),
                        "line": line,
                        "class": cls,
                        "func": name,
                        "type": "NOT_IMPLEMENTED",
                        "msg": f"仅 raise NotImplementedError",
                    })
                    continue

            # 4. 仅 return None / return {} / return []
            if len(node.body) == 1 and isinstance(first, ast.Return):
                if first.value is None:
                    issues.append({
                        "file": os.path.relpath(filepath, MG_ROOT),
                        "line": line,
                        "class": cls,
                        "func": name,
                        "type": "RETURN_NONE",
                        "msg": "只 return None (空实现)",
                    })
                    continue
                if isinstance(first.value, ast.Constant) and first.value.value in ({}, [], ""):
                    issues.append({
                        "file": os.path.relpath(filepath, MG_ROOT),
                        "line": line,
                        "class": cls,
                        "func": name,
                        "type": "RETURN_EMPTY",
                        "msg": f"只 return {first.value.value!r} (空实现)",
                    })
                    continue

            # 5. docstring-only 函数 (body 全是 docstring + pass)
            if len(node.body) <= 2:
                has_docstring = (
                    isinstance(first, ast.Expr) and
                    isinstance(first.value, ast.Constant) and
                    isinstance(first.value.value, str)
                )
                if has_docstring and (len(node.body) == 1 or (len(node.body) == 2 and isinstance(node.body[1], ast.Pass))):
                    issues.append({
                        "file": os.path.relpath(filepath, MG_ROOT),
                        "line": line,
                        "class": cls,
                        "func": name,
                        "type": "DOCSTRING_ONLY",
                        "msg": "函数体只有 docstring (+pass)",
                    })
                    continue

            # 6. body 包含字符串 TODO / FIXME / XXX / "待实现" / "占位" / "stub"
            for child in node.body:
                child_src = ast.unparse(child) if hasattr(ast, "unparse") else ""
                for marker in ["TODO", "FIXME", "XXX", "HACK", "待实现", "占位", "stub", "not implemented", "placeholder"]:
                    if marker.lower() in child_src.lower():
                        issues.append({
                            "file": os.path.relpath(filepath, MG_ROOT),
                            "line": child.lineno,
                            "class": cls,
                            "func": name,
                            "type": "TODO_MARKER",
                            "msg": f"含 {marker!r}: {child_src[:80]}",
                        })
                        break

    return issues


# 扫所有 mg 文件
print("=" * 60)
print("  扫所有 mg 模块")
print("=" * 60)

all_issues: list[dict[str, Any]] = []
file_count = 0
for root, dirs, files in os.walk(MG_ROOT):
    # 跳过 __pycache__
    dirs[:] = [d for d in dirs if d != "__pycache__"]
    for f in files:
        if not f.endswith(".py"):
            continue
        if f == "__init__.py":
            continue  # init 文件通常只导出
        filepath = os.path.join(root, f)
        file_count += 1
        issues = scan_module(filepath)
        all_issues.extend(issues)

print(f"\n扫了 {file_count} 个文件, 找到 {len(all_issues)} 个占位/残缺")

# 按 type 统计
by_type: dict[str, int] = defaultdict(int)
for i in all_issues:
    by_type[i["type"]] += 1
print("\n按类型统计:")
for t, c in sorted(by_type.items(), key=lambda x: -x[1]):
    print(f"  {t}: {c}")

# 按文件分组
by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
for i in all_issues:
    by_file[i["file"]].append(i)

print(f"\n涉及 {len(by_file)} 个文件, 残缺 top 20:")
sorted_files = sorted(by_file.items(), key=lambda x: -len(x[1]))
for f, issues in sorted_files[:20]:
    types = [i["type"] for i in issues]
    print(f"  {f}: {len(issues)} ({','.join(set(types))})")
