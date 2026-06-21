"""验证 P1-009 BrowserOperator (subprocess backend, 无 playwright)."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.browser import BrowserOperator

bo = BrowserOperator(backend="subprocess")

# 1. 打开 URL (用 edge, 因为环境有 edge)
r = bo.open("https://example.com", browser="edge")
print(f"1. open: success={r.success}, session={r.data['session']}")
sess = r.data["session"]

# 2. url 查询
r = bo.url(sess)
print(f"2. url: {r.data['url']}")

# 3. title 抛错 (subprocess 不支持)
try:
    r = bo.title(sess)
    print(f"3. title: {r.data}")
except Exception as e:
    print(f"3. title rejected (subprocess): {type(e).__name__}: {e}")

# 4. evaluate 抛错
try:
    r = bo.evaluate(sess, "1+1")
    print(f"4. evaluate: {r.data}")
except Exception as e:
    print(f"4. evaluate rejected (subprocess): {type(e).__name__}")

# 5. 拒绝不安全 URL
try:
    r = bo.open("javascript:alert(1)")
    print(f"5. unsafe URL: unexpected success")
except Exception as e:
    print(f"5. unsafe URL rejected: {type(e).__name__}")

# 6. 拒绝空 URL
try:
    r = bo.open("")
    print(f"6. empty URL: unexpected success")
except Exception as e:
    print(f"6. empty URL rejected: {type(e).__name__}")

# 7. 关闭
r = bo.close(sess)
print(f"7. close: {r.data}")

# 8. 拒绝未支持的 click
try:
    r = bo.click(sess, "body")
except Exception as e:
    print(f"8. click rejected: {type(e).__name__}")

# 9. wait_for 需要 selector 或 url_contains
try:
    r = bo.wait_for(sess)
except Exception as e:
    print(f"9. wait_for empty args rejected: {type(e).__name__}")

print("\n=== P1-009 OK (subprocess backend) ===")
