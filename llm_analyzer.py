"""
AIoT Vision Framework - LLM Analyzer
整合 Claude Vision API 進行影像分析
"""
import base64
import logging
import cv2
import numpy as np
import anthropic
from dataclasses import dataclass
from config import LLMConfig

logger = logging.getLogger(__name__)


@dataclass
class AnalysisResult:
    status: str          # "正常" | "警告" | "危險" | "未知"
    description: str
    raw_response: str
    trigger_reason: str
    timestamp: float


def frame_to_base64(frame: np.ndarray, quality: int = 85) -> str:
    """將 OpenCV BGR 幀轉為 base64 JPEG"""
    encode_params = [cv2.IMWRITE_JPEG_QUALITY, quality]
    _, buffer = cv2.imencode(".jpg", frame, encode_params)
    return base64.standard_b64encode(buffer).decode("utf-8")


def parse_status(text: str) -> str:
    """從 LLM 回應中解析狀態標籤"""
    for label in ["危險", "警告", "正常"]:
        if label in text:
            return label
    return "未知"


class LLMAnalyzer:
    def __init__(self, config: LLMConfig):
        if not config.api_key:
            raise ValueError(
                "缺少 ANTHROPIC_API_KEY，請設定環境變數：\n"
                "  export ANTHROPIC_API_KEY='your-key-here'"
            )
        self.config = config
        self.client = anthropic.Anthropic(api_key=config.api_key)
        self._call_count = 0
        logger.info(f"LLM 分析器初始化完成，模型：{config.model}")

    def analyze(self, frame: np.ndarray, trigger_reason: str = "") -> AnalysisResult:
        """發送影像到 Claude API 進行分析"""
        import time
        self._call_count += 1
        logger.info(f"[LLM] 第 {self._call_count} 次分析，原因：{trigger_reason}")

        image_data = frame_to_base64(frame)

        message = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            system=self.config.system_prompt,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": image_data,
                            },
                        },
                        {
                            "type": "text",
                            "text": self.config.user_prompt,
                        },
                    ],
                }
            ],
        )

        raw = message.content[0].text
        status = parse_status(raw)

        result = AnalysisResult(
            status=status,
            description=raw,
            raw_response=raw,
            trigger_reason=trigger_reason,
            timestamp=time.time(),
        )
        logger.info(f"[LLM] 分析結果：{status}")
        return result

    @property
    def call_count(self) -> int:
        return self._call_count
