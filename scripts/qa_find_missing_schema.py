"""QA-R3 批量修所有缺 input_schema 绑定的 workflow."""

import ast
import os
import sys
import re

MG = r"D:\MG_MGX\mg\workflows"


def find_missing_schema(filepath: str) -> tuple[str, str] | None:
    """找一个 workflow 文件, 看是否缺 input_schema = XxxInput 绑定.

    Returns: (class_name, input_class_name) if missing, else None.
    """
    with open(filepath, "r", encoding="utf-8") as f:
        src = f.read()
    try:
        tree = ast.parse(src)
    except Exception:
        return None
    # 找 class XYZWorkflow(BaseWorkflow):
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            # 是否 BaseWorkflow 子类
            bases = [b.id for b in node.bases if isinstance(b, ast.Name)]
            if "BaseWorkflow" not in bases:
                continue
            # 找 input_schema = XxxInput
            has_input_schema = False
            for stmt in node.body:
                if isinstance(stmt, ast.Assign):
                    for t in stmt.targets:
                        if isinstance(t, ast.Name) and t.id == "input_schema":
                            has_input_schema = True
                            break
            if has_input_schema:
                continue
            # 找文件里定义的 XxxInput 类
            input_class = None
            for n in tree.body:
                if isinstance(n, ast.ClassDef) and n.name.endswith("Input") and n.name != node.name:
                    input_class = n.name
                    break
            if input_class:
                return (node.name, input_class)
    return None


# 扫
print("=" * 60)
print("  扫所有 workflow 缺 input_schema 绑定")
print("=" * 60)
missing: list[tuple[str, str, str]] = []  # (file, class, input_class)
for root, dirs, files in os.walk(MG):
    dirs[:] = [d for d in dirs if d != "__pycache__"]
    for f in files:
        if not f.endswith(".py") or f.startswith("__"):
            continue
        full = os.path.join(root, f)
        result = find_missing_schema(full)
        if result:
            cls_name, input_cls = result
            rel = full.replace("D:\\MG_MGX\\", "").replace("\\", "/")
            missing.append((rel, cls_name, input_cls))
            print(f"  [MISSING] {rel}: class {cls_name} 缺 input_schema = {input_cls}")

print(f"\n共 {len(missing)} 个文件缺 input_schema 绑定")
