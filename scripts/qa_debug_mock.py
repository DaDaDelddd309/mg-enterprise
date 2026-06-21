"""debug mock."""
import sys
sys.path.insert(0, r"D:\MG_MGX")
import mg.workflows.data.excel_process
from mg.workflows.registry import WorkflowRegistry

reg = WorkflowRegistry()
cls = reg.get("excel_process")
inst = cls()
schema = inst.input_schema

inputs = {}
for fname, finfo in schema.model_fields.items():
    is_required = finfo.default is ... or str(type(finfo.default).__name__) == "PydanticUndefinedType"
    if not is_required:
        continue
    f_lower = fname.lower()
    # 模拟 mock 逻辑
    if f_lower in ("excel", "xlsx", "xlsx_path"):
        inputs[fname] = "D:/MG_MGX/outputs/qa_r3/data.xlsx"
    elif f_lower in ("output", "output_path", "output_file", "output_xlsx"):
        inputs[fname] = "D:/MG_MGX/outputs/qa_r3/out.xlsx"
    else:
        inputs[fname] = "test"

print("Required fields mock:", inputs)
