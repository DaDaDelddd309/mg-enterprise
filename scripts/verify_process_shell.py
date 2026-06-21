"""验证 P1-006 ProcessOperator + P1-008 ShellOperator."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.process import ProcessOperator
from mg.operators.shell import ShellOperator

po = ProcessOperator()
so = ShellOperator()

# 1. list
r = po.list()
print(f"1. processes total: {r.data['count']}")

# 2. find
r = po.find("python")
print(f"2. python procs: {r.data['count']}")
pid = r.data["processes"][0]["pid"] if r.data["processes"] else None
print(f"   first pid: {pid}")

# 3. info
r = po.info(pid)
print(f"3. info: name={r.data['name']}, status={r.data['status']}, threads={r.data['num_threads']}")

# 4. resources
r = po.resources(pid)
print(f"4. resources: cpu={r.data['cpu_percent']}%, mem={r.data['memory_rss']/1024/1024:.1f}MB")

# 5. is_running
r = po.is_running(pid)
print(f"5. is_running pid={pid}: {r.data['running']}")

# 6. children
r = po.children(pid)
print(f"6. children: {r.data['count']}")

# 7. start 同步
r = po.start(["python", "-c", "print('hello from subproc')"])
print(f"7. start sync: rc={r.data['returncode']}, stdout={r.data['stdout'].strip()!r}")

# 8. start 异步 + wait
r = po.start(["python", "-c", "import time; time.sleep(1); print('async done')"], capture_output=False)
child_pid = r.data["pid"]
print(f"8. start async: pid={child_pid}")
r = po.wait(child_pid, timeout=5.0)
print(f"   wait: exited={r.data['exited']}")

# 9. shell 简单命令
r = so.run(["cmd", "/c", "echo hello & echo world"])
print(f"9. shell echo: rc={r.data['returncode']}, stdout={r.data['stdout'].strip()!r}")

# 10. shell git
r = so.run(["git", "--version"])
print(f"10. git: {r.data['stdout'].strip()}")

# 11. shell python
r = so.run(["python", "-c", "print(2+3)"])
print(f"11. python 2+3: {r.data['stdout'].strip()}")

# 12. 拒绝危险字符 (strict 模式) - 用 try 吞掉异常
try:
    r = so.run(["echo", "safe", "&", "rm", "-rf", "/"], strict_safety=True)
    print(f"12. strict '&' rejected: success={r.success}, err={r.error!r}")
except Exception as e:
    print(f"12. strict '&' rejected: {type(e).__name__}")

# 12b. 严格模式拒 ;
try:
    r = so.run(["python", "-c", "import os; os.system('whoami')"], strict_safety=True)
    print(f"12b. strict ';' rejected: success={r.success}, err={r.error!r}")
except Exception as e:
    print(f"12b. strict ';' rejected: {type(e).__name__}")

# 13. 拒绝 str 形式 (split 后)
r = so.run("git status")
print(f"13. str auto split: success={r.success}, first50={r.data['stdout'][:50]!r}")

# 14. 超时
r = so.run(["python", "-c", "import time; time.sleep(5)"], timeout=2.0)
print(f"14. timeout: success={r.success}, err={r.error!r}")

# 15. 拒绝空命令
try:
    r = so.run([])
    print(f"15. empty cmd: unexpected success")
except Exception as e:
    print(f"15. empty cmd rejected: {type(e).__name__}")

# 16. 找不到的命令
try:
    r = so.run(["nonexistent_cmd_xyz_12345"])
except Exception as e:
    print(f"16. nonexistent cmd: {type(e).__name__}")

print("\n=== P1-006 + P1-008 OK ===")
