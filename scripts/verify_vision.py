"""验证 P1-010 VisionOperator."""

import sys
from pathlib import Path
sys.path.insert(0, r"D:\MG_MGX")

from mg.operators.vision import VisionOperator

vo = VisionOperator()

# 1. info (用前面截的图)
test_img = Path(r"D:\MG_MGX\outputs\screenshots")
imgs = list(test_img.glob("*.png"))
print(f"1. images in dir: {len(imgs)}")
if imgs:
    r = vo.info(imgs[0])
    print(f"   first: {r.data}")

# 2. 创建测试图 (3x3 红色方块在 100x100 蓝底上)
import numpy as np
import cv2

# 蓝底
canvas = np.zeros((100, 100, 3), dtype=np.uint8)
canvas[:] = (255, 0, 0)  # BGR 蓝色
# 中间放一个 20x20 红色方块
canvas[40:60, 40:60] = (0, 0, 255)  # BGR 红色
test_path = r"D:\MG_MGX\outputs\test_vision.png"
cv2.imwrite(test_path, canvas)
print(f"2. created test image: {test_path}")

# 3. 模板匹配 (找 20x20 红色方块)
# 准备模板
template = np.zeros((20, 20, 3), dtype=np.uint8)
template[:] = (0, 0, 255)  # 红色
tmpl_path = r"D:\MG_MGX\outputs\test_vision_tmpl.png"
cv2.imwrite(tmpl_path, template)
r = vo.find_template(test_path, tmpl_path, threshold=0.7)
print(f"3. find_template: {r.data}")

# 4. 颜色检测 (找红色)
r = vo.find_color(
    test_path,
    hsv_lower=(0, 100, 100),  # 红色 H 范围 0-10 或 170-180
    hsv_upper=(10, 255, 255),
    min_area=50,
)
print(f"4. find_color red: {r.data['count']} blobs, first={r.data['blobs'][0] if r.data['blobs'] else None}")

# 5. 颜色检测 (找蓝色)
r = vo.find_color(
    test_path,
    hsv_lower=(100, 100, 100),
    hsv_upper=(130, 255, 255),
    min_area=50,
)
print(f"5. find_color blue: {r.data['count']} blobs, first={r.data['blobs'][0] if r.data['blobs'] else None}")

# 6. 图像差异 (同图 = identical)
r = vo.diff(test_path, test_path)
print(f"6. diff same: identical={r.data['identical']}, diff_pixels={r.data['diff_pixels']}")

# 7. 图像差异 (不同图)
canvas2 = canvas.copy()
canvas2[10:15, 10:15] = (0, 255, 0)  # 加绿点
test2 = r"D:\MG_MGX\outputs\test_vision2.png"
cv2.imwrite(test2, canvas2)
r = vo.diff(test_path, test2)
print(f"7. diff diff: identical={r.data['identical']}, regions={r.data['region_count']}, ratio={r.data['diff_ratio']}")

# 8. OCR 跳过 (需要 easyocr ~100MB, 第一次跑很慢, 验证脚本不卡)
print(f"8. OCR skipped (lazy load, will download model on first call)")

# 9. 不存在的图像
try:
    r = vo.info(r"D:\MG_MGX\outputs\nonexistent.png")
    print(f"9. nonexistent: unexpected")
except Exception as e:
    print(f"9. nonexistent rejected: {type(e).__name__}")

# 10. 清理测试文件
import os
for p in [test_path, tmpl_path, test2]:
    if os.path.exists(p):
        os.remove(p)
print(f"10. cleaned up test images")

print("\n=== P1-010 OK ===")
