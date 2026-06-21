"""验证 P1-004 WindowOperator."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.window import WindowOperator

wo = WindowOperator()

# 1. list windows
r = wo.list_windows()
print(f"1. visible windows: {r.data['count']}")
if r.data["count"] > 0:
    for i, w in enumerate(r.data["windows"][:5]):
        print(f"   {i+1}. [{w.get('hwnd','?')}] {w['title'][:50]} @ ({w['x']},{w['y']}) {w['width']}x{w['height']}")

# 2. get active
r = wo.get_active()
print(f"2. active window: {r.data['window']}")

# 3. find by title (模糊)
r = wo.find_by_title("MG", exact=False)
print(f"3. find 'MG' (fuzzy): {r.data['count']} matches")
for w in r.data["windows"][:3]:
    print(f"   {w['title'][:60]}")

# 4. find by title (精确, 应该 0)
r = wo.find_by_title("NonexistentWindowXYZ_12345", exact=True)
print(f"4. find exact nonexistent: {r.data['count']} matches")

# 5. get bounds
if r2 := wo.list_windows().data["count"]:
    first = wo.list_windows().data["windows"][0]
    hwnd = first.get("hwnd")
    r = wo.get_bounds(hwnd)
    print(f"5. bounds of '{first['title'][:30]}': {r.data}")

# 6. set_bounds (调整窗口位置和大小, 用第一个窗口)
wins = wo.list_windows().data["windows"]
if wins:
    target = wins[0]
    hwnd = target["hwnd"]
    r = wo.set_bounds(hwnd, x=100, y=100, width=800, height=600)
    print(f"6. set_bounds: {r.data}")
    r = wo.get_bounds(hwnd)
    print(f"   verify: {r.data}")

# 7. move + resize
if wins:
    r = wo.move(hwnd, 200, 150)
    print(f"7. move: {r.data}")
    r = wo.resize(hwnd, 1024, 768)
    print(f"7b. resize: {r.data}")
    r = wo.get_bounds(hwnd)
    print(f"   verify: {r.data}")

# 8. min / max / restore
if wins:
    r = wo.minimize(hwnd)
    print(f"8. minimize: {r.data}")
    r = wo.restore(hwnd)
    print(f"8b. restore: {r.data}")
    r = wo.maximize(hwnd)
    print(f"8c. maximize: {r.data}")
    r = wo.restore(hwnd)
    print(f"8d. restore: {r.data}")

# 9. 拒绝空 title
try:
    r = wo.find_by_title("")
    print(f"9. empty title: unexpected success")
except Exception as e:
    print(f"9. empty title rejected: {type(e).__name__}")

# 10. 拒绝非法 size
if wins:
    try:
        r = wo.set_bounds(hwnd, width=-1, height=-1)
        print(f"10. negative size: unexpected success")
    except Exception as e:
        print(f"10. negative size rejected: {type(e).__name__}")

print("\n=== P1-004 OK ===")
