"""VirtualSignalSimulator - 虚拟信号生成 (鼠标/键盘/滚动).

反指纹核心:
    - 鼠标: 贝塞尔曲线 + 变速 + 抖动
    - 键盘: 节奏曲线 + 误触-修正
    - 滚动: 缓动函数 + 停顿
    - 触摸: 手势模拟

算法基于真实人类行为统计 (Fitts' Law / Keystroke Dynamics).
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import Any

from mg.core.errors import ErrorCode, OperatorError
from mg.utils.logger import get_logger

_log = get_logger(__name__)


# ==========================================================
# 鼠标虚拟信号
# ==========================================================

@dataclass
class MousePoint:
    x: int
    y: int
    t: float  # 时间戳 (秒)


class VirtualSignalSimulator:
    """虚拟信号生成器."""

    # ==========================================================
    # 鼠标 - 贝塞尔曲线
    # ==========================================================

    def mouse_move_path(
        self,
        start: tuple[int, int],
        end: tuple[int, int],
        duration: float = 0.5,
        steps: int = 30,
        curvature: float = 0.3,
    ) -> list[MousePoint]:
        """生成贝塞尔曲线鼠标移动路径.

        Args:
            start: 起点 (x, y)
            end: 终点 (x, y)
            duration: 总时长 (秒)
            steps: 路径点数
            curvature: 弯曲度 (0=直线, 1=强弯)
        """
        sx, sy = start
        ex, ey = end
        dx = ex - sx
        dy = ey - sy
        dist = math.hypot(dx, dy)

        # 控制点 (垂直偏移)
        if dist < 5:
            # 太近, 直线
            return [MousePoint(sx, sy, 0), MousePoint(ex, ey, duration)]

        # 单位法向量
        nx = -dy / dist
        ny = dx / dist
        # 弯曲度按距离缩放
        max_offset = dist * curvature
        offset = random.uniform(-max_offset, max_offset)
        cx1 = sx + dx * 0.25 + nx * offset
        cy1 = sy + dy * 0.25 + ny * offset
        cx2 = sx + dx * 0.75 + nx * offset * 0.5
        cy2 = sy + dy * 0.75 + ny * offset * 0.5

        points: list[MousePoint] = []
        for i in range(steps + 1):
            t = i / steps
            # 贝塞尔 (3 次)
            u = 1 - t
            x = u**3 * sx + 3 * u**2 * t * cx1 + 3 * u * t**2 * cx2 + t**3 * ex
            y = u**3 * sy + 3 * u**2 * t * cy1 + 3 * u * t**2 * cy2 + t**3 * ey
            # 变速: 慢启动, 加速, 慢停 (ease-in-out cubic)
            eased = t * t * (3 - 2 * t)
            pt = MousePoint(int(x), int(y), eased * duration)
            # 加微抖动 (1-2 像素)
            if 0 < i < steps:
                pt.x += random.randint(-1, 1)
                pt.y += random.randint(-1, 1)
            points.append(pt)
        return points

    def mouse_pace(self, distance: int) -> float:
        """Fitts' Law: 根据距离返回合理 duration (秒).

        Fitts' Law: T = a + b * log2(D/W + 1)
        简化: 距离越远, 时间越长 (有上限).
        """
        if distance < 5:
            return random.uniform(0.05, 0.1)
        # 经验: 100px ~ 0.3s, 1000px ~ 0.8s
        return min(0.05 + 0.0006 * distance, 1.5)

    # ==========================================================
    # 键盘 - 节奏曲线
    # ==========================================================

    def keyboard_intervals(
        self,
        text_length: int,
        base_cpm: int = 300,  # 基础每分钟字数
        variance: float = 0.3,
    ) -> list[float]:
        """生成键盘按键间隔 (秒).

        真实人按键不是匀速, 有节奏 (思考/停顿 + 偶尔快).
        模拟: 平均间隔 + 高斯扰动 + 5% 概率慢停顿 (思考).
        """
        if text_length <= 0:
            return []
        # 平均间隔
        avg_interval = 60.0 / base_cpm
        intervals: list[float] = []
        for i in range(text_length):
            # 90% 正常, 10% 慢 (思考)
            if random.random() < 0.1:
                # 慢: 0.3-0.8 秒
                intervals.append(random.uniform(0.3, 0.8))
            else:
                # 正常: 平均 ± 30%
                v = random.gauss(avg_interval, avg_interval * variance)
                intervals.append(max(0.03, v))
        return intervals

    def keyboard_typo_rate(self, text_length: int, base_rate: float = 0.02) -> int:
        """估算误触次数 (0-2% 概率)."""
        return int(text_length * base_rate * random.uniform(0.5, 1.5))

    # ==========================================================
    # 滚动
    # ==========================================================

    def scroll_path(
        self,
        total_pixels: int,
        duration: float = 1.0,
        steps: int = 20,
    ) -> list[tuple[int, float]]:
        """生成滚动路径 (delta_y, time).

        模拟: 先大后小 (惯性), 中间有停顿.
        """
        if total_pixels <= 0:
            return []
        result: list[tuple[int, float]] = []
        for i in range(steps):
            t = i / steps
            # ease-out: 开始快, 结束慢
            eased = 1 - (1 - t) ** 2
            # 当前累计距离
            cumulative = int(total_pixels * eased)
            # 增量
            if i == 0:
                delta = cumulative
            else:
                prev = int(total_pixels * (1 - (1 - (i - 1) / steps) ** 2))
                delta = cumulative - prev
            # 5% 概率停顿 (不滚)
            if random.random() < 0.05 and i not in (0, steps - 1):
                delta = 0
            result.append((delta, t * duration))
        return result

    def scroll_pause(self) -> float:
        """滚动间隔停顿 (秒, 模拟读内容)."""
        return random.uniform(0.5, 2.5)

    # ==========================================================
    # 触摸 (移动端)
    # ==========================================================

    def touch_swipe_path(
        self,
        start: tuple[int, int],
        end: tuple[int, int],
        duration: float = 0.3,
        steps: int = 15,
    ) -> list[tuple[int, int, float]]:
        """触摸滑动路径 (x, y, t)."""
        sx, sy = start
        ex, ey = end
        points: list[tuple[int, int, float]] = []
        for i in range(steps + 1):
            t = i / steps
            x = sx + (ex - sx) * t
            y = sy + (ey - sy) * t
            # 加抖动
            if 0 < i < steps:
                x += random.uniform(-2, 2)
                y += random.uniform(-2, 2)
            points.append((int(x), int(y), t * duration))
        return points

    def touch_tap_duration(self) -> float:
        """tap 按住时长 (50-200ms)."""
        return random.uniform(0.05, 0.2)

    # ==========================================================
    # 综合模拟
    # ==========================================================

    def simulate_human_typing(
        self,
        text: str,
        base_cpm: int = 300,
    ) -> list[tuple[str, float]]:
        """生成模拟打字序列 (char, delay_before).

        含 2% 误触 + 修正 (即: 输入错误字符 + 短暂停顿 + backspace + 正确字符).
        """
        if not text:
            return []
        intervals = self.keyboard_intervals(len(text), base_cpm=base_cpm)
        typo_count = self.keyboard_typo_rate(len(text))
        # 随机选 typo 位置
        typo_positions = set(random.sample(range(len(text)), min(typo_count, len(text))))
        sequence: list[tuple[str, float]] = []
        prev_interval = 0.0
        for i, ch in enumerate(text):
            interval = intervals[i] if i < len(intervals) else 0.1
            sequence.append((ch, prev_interval))
            prev_interval = interval
            # 误触
            if i in typo_positions and ch.isalnum():
                # 错误字符
                wrong = random.choice("abcdefghijklmnopqrstuvwxyz") if ch.isascii() else "x"
                sequence.append((wrong, 0.05))
                # 修正 (backspace)
                sequence.append(("\b", 0.1))
        return sequence


__all__ = ["VirtualSignalSimulator", "MousePoint"]
