"""
Example Plugin: OCRAdapter - OCR 适配器接入示例.
展示: 业务层用 Adapter Bus 调 OCR, 不直接调 SDK.

实际使用时, 替换 MockOCR 的 handle() 为真实 SDK 调用 (Tesseract / PaddleOCR / 云 API).

Usage:
    from mg.adapter import AdapterBus, AdapterRequest, AdapterCapability
    from plugins.examples.ocr_adapter import MockOCR
    bus = AdapterBus()
    bus.register(MockOCR(api_key="xxx"))
    resp = bus.call(AdapterRequest(
        capability=AdapterCapability.OCR,
        payload={"image_path": "test.png"},
    ))
"""
from mg.plugin import plugin, PluginType
from mg.adapter import Adapter, AdapterCapability, AdapterRequest, AdapterResponse


@plugin(
    name="ocr_mock",
    plugin_type=PluginType.ADAPTER,
    version="1.0.0",
    description="OCR 适配器示例 (Mock, 替换 handle() 接真 SDK)",
    author="MG Team",
    config_schema={
        "api_key": {"type": "string", "default": ""},
        "language": {"type": "string", "default": "zh-CN"},
    },
)
class MockOCR(Adapter):
    name = "ocr_mock"
    capabilities = [AdapterCapability.OCR]

    def __init__(self, api_key: str = "", language: str = "zh-CN") -> None:
        self.api_key = api_key
        self.language = language
        self._configured = bool(api_key) or True  # Mock 总可用

    def is_configured(self) -> bool:
        return self._configured

    def handle(self, req: AdapterRequest) -> AdapterResponse:
        """Mock OCR - 真接入时改为 SDK 调用."""
        img_path = req.payload.get("image_path", "")
        if not img_path:
            return AdapterResponse(ok=False, error="missing image_path")
        # 真接入示例:
        #   import pytesseract
        #   from PIL import Image
        #   text = pytesseract.image_to_string(Image.open(img_path), lang=self.language)
        text = f"[Mock OCR for {img_path}, lang={self.language}]"
        return AdapterResponse(ok=True, data={"text": text, "lang": self.language})
