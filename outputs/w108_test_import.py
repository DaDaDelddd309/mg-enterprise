"""W108 试 import F 版模块."""
import sys
sys.path.insert(0, 'F:/MG')
sys.path.insert(0, 'D:/MG_MGX')

# F 版 vs D 版命名冲突: mg.causal vs mg.causal_dag
# F 版独立, 不跟 D 版冲突
import mg.causal_dag as cd
print(f"causal_dag: {cd}")
print(f"  classes: {[n for n in dir(cd) if not n.startswith('_')][:15]}")

import mg.planner as pl
print(f"planner: {pl}")
print(f"  classes: {[n for n in dir(pl) if not n.startswith('_')][:15]}")

import mg.tianji_smart as ts
print(f"tianji_smart: {ts}")
print(f"  classes: {[n for n in dir(ts) if not n.startswith('_')][:15]}")

import mg.executor as ex
print(f"executor: {ex}")
print(f"  classes: {[n for n in dir(ex) if not n.startswith('_')][:15]}")

import mg.agent as ag
print(f"agent: {ag}")
print(f"  classes: {[n for n in dir(ag) if not n.startswith('_')][:15]}")
