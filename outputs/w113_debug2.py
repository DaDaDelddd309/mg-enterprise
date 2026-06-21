"""W113 single step debug."""
import sys
sys.path.insert(0, 'D:/MG_MGX')
from mg.w113_w114_wizard_tree import build_loan_wizard

w, t = build_loan_wizard()

print(f"init: current_step = {w.state.current_step}")
print(f"step1.next_step = {w.steps['step1'].next_step}")
print(f"step1.prev_step = {w.steps['step1'].prev_step}")
print(f"get_next_step() = {w.get_next_step()}")

# 真填 step1
r = w.fill_current_step({"name": "王五", "age": 35, "occupation": "工程师", "monthly_income": 25000})
print(f"after fill: current_step = {w.state.current_step}")

# 真 next
n = w.go_next()
print(f"after go_next: {n}")
print(f"current_step = {w.state.current_step}")