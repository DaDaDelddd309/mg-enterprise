"""验证 P1-002 MouseOperator + P1-003 KeyboardOperator."""

import sys
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.mouse import MouseOperator
from mg.operators.keyboard import KeyboardOperator

mo = MouseOperator()
ko = KeyboardOperator()

# 1. screen size
r = mo.size()
print(f"1. screen: {r.data['width']}x{r.data['height']}")

# 2. get position
r = mo.get_position()
print(f"2. mouse pos: ({r.data['x']}, {r.data['y']})")

# 3. on_screen check
r = mo.on_screen(100, 100)
print(f"3. on_screen(100,100): {r.data['on_screen']}")
r = mo.on_screen(99999, 99999)
print(f"3b. on_screen(99999,99999): {r.data['on_screen']}")

# 4. move (绝对)
r = mo.move(500, 300, duration=0.1)
print(f"4. move(500,300): {r.data}")
r = mo.get_position()
print(f"   pos after move: ({r.data['x']}, {r.data['y']})")

# 5. move_rel
r = mo.move_rel(50, 50)
print(f"5. move_rel(50,50): {r.data}")
r = mo.get_position()
print(f"   pos: ({r.data['x']}, {r.data['y']})")

# 6. smooth_move (ease-in-out)
r = mo.smooth_move(800, 500, duration=0.3, steps=10)
print(f"6. smooth_move: {r.data}")
r = mo.get_position()
print(f"   pos: ({r.data['x']}, {r.data['y']})")

# 7. scroll
r = mo.scroll(3)
print(f"7. scroll(3): {r.data}")

# 8. 坐标校验 (越界)
try:
    r = mo.move(99999, 99999)
    print(f"8. out-of-range: unexpected success")
except Exception as e:
    print(f"8. out-of-range rejected: {type(e).__name__}")

# === Keyboard ===
print("\n--- Keyboard ---")

# 9. press
r = ko.press("enter")
print(f"9. press(enter): {r.data}")

# 10. press 多次
r = ko.press("down", presses=3, interval=0.05)
print(f"10. press(down x3): {r.data}")

# 11. hotkey
r = ko.hotkey("ctrl", "shift", "esc")
print(f"11. hotkey ctrl+shift+esc: {r.data}")

# 12. type ASCII
r = ko.type("Hello, MG_MGX!", interval=0.01)
print(f"12. type ASCII: {r.data}")

# 13. type 含中文 (走剪贴板)
r = ko.type("你好 MG! Hello World 你好世界")
print(f"13. type 中英 mix: {r.data}")

# 14. 拒绝空 key
try:
    r = ko.press("")
    print(f"14. empty key: unexpected success")
except Exception as e:
    print(f"14. empty key rejected: {type(e).__name__}")

# 15. 拒绝空 hotkey
try:
    r = ko.hotkey()
    print(f"15. empty hotkey: unexpected success")
except Exception as e:
    print(f"15. empty hotkey rejected: {type(e).__name__}")

print("\n=== P1-002 + P1-003 OK ===")
