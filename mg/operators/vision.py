"""VisionOperator - 视觉/图像理解操作员.

特性:
    - 截图区域识别 (用本地模型 或 调用 API)
    - 模板匹配 (template matching via OpenCV)
    - 文字检测 (OCR via easyocr / paddleocr / tesseract)
    - 颜色检测 (HSV 范围)
    - 图像差异 (像素对比)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from mg.core.errors import ErrorCode, OperatorError
from mg.operators.base import BaseOperator, OperatorResult


class VisionOperator(BaseOperator):
    """视觉操作员.

    能力:
        - 模板匹配: find_template (在屏幕/图像中找子图)
        - 颜色检测: find_color (HSV 范围)
        - 文字检测: ocr (使用 easyocr/tesseract)
        - 图像差异: diff
        - 图像信息: info
    """

    name = "vision"
    description = "视觉/图像理解 (模板匹配/颜色/OCR/差异)"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._cv2: Any = None
        self._np: Any = None
        self._PIL: Any = None
        self._ocr: Any = None
        self._load_deps()

    def _load_deps(self) -> None:
        if self._cv2 is None:
            try:
                import cv2  # type: ignore
                import numpy as np
                self._cv2 = cv2
                self._np = np
            except ImportError as e:
                raise OperatorError(
                    "opencv-python not installed. Run: pip install opencv-python numpy",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )
        if self._PIL is None:
            try:
                from PIL import Image
                self._PIL = Image
            except ImportError as e:
                raise OperatorError(
                    "Pillow not installed",
                    code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    cause=e,
                )

    def _load_ocr(self) -> None:
        """懒加载 OCR (可选, 较重)."""
        if self._ocr is None:
            try:
                import easyocr
                # 第一次会下载模型 (~100MB, GPU/CPU 自动)
                self._ocr = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)
            except ImportError:
                try:
                    import pytesseract
                    self._ocr = pytesseract
                except ImportError:
                    raise OperatorError(
                        "OCR requires easyocr or pytesseract. "
                        "Run: pip install easyocr  (or pytesseract + install tesseract)",
                        code=ErrorCode.OPERATOR_PLATFORM_UNSUPPORTED,
                    )

    # ==========================================================
    # 模板匹配
    # ==========================================================

    def find_template(
        self,
        image_path: str | Path,
        template_path: str | Path,
        threshold: float = 0.8,
    ) -> OperatorResult:
        """在 image 中找 template, 返回 (x, y, confidence)."""
        img = self._cv2.imread(str(image_path), self._cv2.IMREAD_COLOR)
        if img is None:
            raise OperatorError(
                f"Cannot read image: {image_path}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )
        tmpl = self._cv2.imread(str(template_path), self._cv2.IMREAD_COLOR)
        if tmpl is None:
            raise OperatorError(
                f"Cannot read template: {template_path}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )
        result = self._cv2.matchTemplate(img, tmpl, self._cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = self._cv2.minMaxLoc(result)
        h, w = tmpl.shape[:2]
        if max_val >= threshold:
            x, y = max_loc
            return OperatorResult(
                success=True,
                data={
                    "found": True,
                    "x": x, "y": y,
                    "width": w, "height": h,
                    "confidence": float(max_val),
                    "center": (x + w // 2, y + h // 2),
                },
                operator=self.name,
            )
        return OperatorResult(
            success=True,
            data={
                "found": False,
                "x": 0, "y": 0,
                "width": w, "height": h,
                "confidence": float(max_val),
                "threshold": threshold,
            },
            operator=self.name,
        )

    # ==========================================================
    # 颜色检测
    # ==========================================================

    def find_color(
        self,
        image_path: str | Path,
        hsv_lower: tuple[int, int, int],
        hsv_upper: tuple[int, int, int],
        min_area: int = 100,
    ) -> OperatorResult:
        """在 image 中找 HSV 范围的颜色块.

        Args:
            image_path: 图像路径
            hsv_lower: HSV 下限 (H:0-179, S/V:0-255)
            hsv_upper: HSV 上限
            min_area: 最小色块面积 (像素), 过滤噪点
        """
        img = self._cv2.imread(str(image_path))
        if img is None:
            raise OperatorError(
                f"Cannot read image: {image_path}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )
        hsv = self._cv2.cvtColor(img, self._cv2.COLOR_BGR2HSV)
        mask = self._cv2.inRange(hsv, self._np.array(hsv_lower), self._np.array(hsv_upper))
        contours, _ = self._cv2.findContours(mask, self._cv2.RETR_EXTERNAL, self._cv2.CHAIN_APPROX_SIMPLE)
        blobs: list[dict[str, Any]] = []
        for c in contours:
            area = self._cv2.contourArea(c)
            if area < min_area:
                continue
            x, y, w, h = self._cv2.boundingRect(c)
            cx, cy = x + w // 2, y + h // 2
            blobs.append({
                "x": x, "y": y, "width": w, "height": h,
                "center": (cx, cy), "area": int(area),
            })
        # 按面积降序
        blobs.sort(key=lambda b: -b["area"])
        return OperatorResult(
            success=True,
            data={"blobs": blobs, "count": len(blobs), "hsv_range": [hsv_lower, hsv_upper]},
            operator=self.name,
        )

    # ==========================================================
    # OCR
    # ==========================================================

    def ocr(
        self,
        image_path: str | Path,
        language: str = "ch_sim+en",
    ) -> OperatorResult:
        """OCR 文字识别."""
        self._load_ocr()
        if hasattr(self._ocr, "readtext"):
            # easyocr
            results = self._ocr.readtext(str(image_path))
            texts = [
                {"text": text, "confidence": float(conf),
                 "bbox": [[int(p[0]), int(p[1])] for p in bbox]}
                for bbox, text, conf in results
            ]
            return OperatorResult(
                success=True,
                data={"texts": texts, "count": len(texts), "engine": "easyocr"},
                operator=self.name,
            )
        # pytesseract
        text = self._ocr.image_to_string(
            self._PIL.open(image_path), lang=language.replace("+", " ")
        )
        return OperatorResult(
            success=True,
            data={"text": text, "engine": "pytesseract"},
            operator=self.name,
        )

    # ==========================================================
    # 图像信息
    # ==========================================================

    def info(self, image_path: str | Path) -> OperatorResult:
        """获取图像信息 (尺寸/模式/大小)."""
        try:
            img = self._PIL.open(image_path)
            return OperatorResult(
                success=True,
                data={
                    "path": str(image_path),
                    "size": img.size,
                    "width": img.size[0],
                    "height": img.size[1],
                    "mode": img.mode,
                    "format": img.format,
                    "file_size": Path(image_path).stat().st_size,
                },
                operator=self.name,
            )
        except Exception as e:
            raise OperatorError(
                f"Cannot read image: {image_path}",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
                cause=e,
            )

    def diff(
        self,
        image1_path: str | Path,
        image2_path: str | Path,
        threshold: int = 30,
    ) -> OperatorResult:
        """图像差异 (返回差异区域 bbox)."""
        img1 = self._cv2.imread(str(image1_path))
        img2 = self._cv2.imread(str(image2_path))
        if img1 is None or img2 is None:
            raise OperatorError(
                f"Cannot read images",
                code=ErrorCode.OPERATOR_EXECUTION_FAILED,
            )
        if img1.shape != img2.shape:
            return OperatorResult(
                success=True,
                data={"identical": False, "shape_match": False, "size1": img1.shape, "size2": img2.shape},
                operator=self.name,
            )
        gray1 = self._cv2.cvtColor(img1, self._cv2.COLOR_BGR2GRAY)
        gray2 = self._cv2.cvtColor(img2, self._cv2.COLOR_BGR2GRAY)
        diff = self._cv2.absdiff(gray1, gray2)
        _, thresh = self._cv2.threshold(diff, threshold, 255, self._cv2.THRESH_BINARY)
        diff_pixels = int(self._np.sum(thresh > 0))
        total_pixels = int(thresh.size)
        diff_ratio = diff_pixels / total_pixels
        # 找差异区域 bbox
        contours, _ = self._cv2.findContours(thresh, self._cv2.RETR_EXTERNAL, self._cv2.CHAIN_APPROX_SIMPLE)
        regions = []
        for c in contours:
            area = self._cv2.contourArea(c)
            if area < 50:
                continue
            x, y, w, h = self._cv2.boundingRect(c)
            regions.append({"x": x, "y": y, "width": w, "height": h, "area": int(area)})
        return OperatorResult(
            success=True,
            data={
                "identical": diff_pixels == 0,
                "shape_match": True,
                "diff_pixels": diff_pixels,
                "diff_ratio": round(diff_ratio, 6),
                "regions": regions,
                "region_count": len(regions),
            },
            operator=self.name,
        )

    # ==========================================================
    # 统一入口
    # ==========================================================

    def execute(self, *args: Any, **kwargs: Any) -> OperatorResult:
        """默认: info()."""
        return self.info(*args, **kwargs)


__all__ = ["VisionOperator"]
