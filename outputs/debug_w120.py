import sys
sys.path.insert(0, r"D:/MG_MGX/mg")
from w115_120_enterprise import E2EFormRunner
from w112_chained_form import FormSchema, FormField
schema = FormSchema("e2e", "Employee Onboard", [
    FormField("name", "Name", "text", required=True),
    FormField("age", "Age", "number", required=True,
              validators=[("age", lambda v, ctx: 18 <= v <= 65, "18-65")]),
    FormField("department", "Dept", "select",
              options=["Tech", "Product"], required=True),
    FormField("position", "Pos", "select",
              options=["Eng", "Mgr"], default="Eng",
              visible_when={"==": ["$department", "Tech"]}),
    FormField("salary", "Salary", "number", required=True,
              validators=[("salary", lambda v, ctx: v >= 5000, ">= 5000")]),
])
vals = {"name": "u", "age": 28, "department": "Tech", "position": "Eng", "salary": 25000}
import traceback
try:
    r = E2EFormRunner().run("<form></form>", schema, vals)
    print(r)
except Exception as e:
    traceback.print_exc()