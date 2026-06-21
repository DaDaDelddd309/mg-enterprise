"""W113 next_step debug2."""
import sys
sys.path.insert(0, 'D:/MG_MGX')
from mg.w113_w114_wizard_tree import build_loan_wizard

w, t = build_loan_wizard()

cur = w.get_current_step()
print(f"cur: {cur}")
print(f"cur.id: {cur.id}")
print(f"cur.next_step: {cur.next_step!r}")
print(f"is None: {cur.next_step is None}")
print(f"w.steps['step1'].next_step: {w.steps['step1'].next_step!r}")
print(f"is same object: {cur is w.steps['step1']}")

# 用 dir 看 dataclass 字段
import dataclasses
print(f"fields: {[f.name for f in dataclasses.fields(cur)]}")
print(f"asdict: {dataclasses.asdict(cur)}")