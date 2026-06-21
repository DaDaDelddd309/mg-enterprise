"""W113 debug."""
import sys
sys.path.insert(0, 'D:/MG_MGX')
from mg.w113_w114_wizard_tree import build_loan_wizard

w, t = build_loan_wizard()

inputs = [
    {'name': '王五', 'age': 35, 'occupation': '工程师', 'monthly_income': 25000},
    {'loan_amount': 800000, 'loan_term_months': 240, 'loan_purpose': '购房'},
    {'guarantor_name': '赵六', 'guarantor_relation': '配偶', 'collateral_type': '房产', 'collateral_value': 1500000},
    {'has_legal_issues': '无', 'credit_score': 780},
]

for i, step_inputs in enumerate(inputs, 1):
    cur = w.get_current_step()
    print(f'\n[{cur.id}] current_step={w.state.current_step}')
    r = w.fill_current_step(step_inputs)
    print(f'  filled: {r["filled"]}')
    print(f'  valid: {r["validation"]["valid"]}')
    nxt = w.go_next()
    print(f'  -> {nxt.get("step") or "FINISHED"} (finished={nxt.get("finished")})')