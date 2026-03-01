"""
AIoT Vision Framework - Smart Frame Selector
智慧幀選取：避免每幀都送 API，大幅降低成本
"""
import time
import cv2
import numpy as np
import logging
from config import FrameSelectorConfig

logger = logging.getLogger(__name__)


class FrameSelector:
    """
    選取策略：
    - motion: 偵測到明顯移動 or 超過 max_interval_sec 強制觸發
    - interval: 固定間隔觸發
    - always: 每幀都觸發（測試用）
    """

    def __init__(self, config: FrameSelectorConfig):
        self.config = config
        self._prev_gray: np.ndarray | None = None
        self._last_trigger_time: float = 0.0
        self._frame_count: int = 0
        self._trigger_count: int = 0

    def should_analyze(self, frame: np.ndarray) -> tuple[bool, str]:
        """
        判斷此幀是否需要送 LLM 分析
        Returns: (should_send, reason)
        """
        self._frame_count += 1
        now = time.time()
        elapsed = now - self._last_trigger_time

        if self.config.mode == "always":
            return self._trigger(now, "always模式")

        if self.config.mode == "interval":
            if elapsed >= self.config.min_interval_sec:
                return self._trigger(now, f"定時觸發 ({elapsed:.1f}s)")
            return False, ""

        # mode == "motion" (預設)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)

        # 強制間隔：太久沒分析就強制送一次
        if elapsed >= self.config.max_interval_sec:
            self._prev_gray = gray
            return self._trigger(now, f"強制定時觸發 ({elapsed:.0f}s)")

        # 最短間隔保護，避免連續觸發
        if elapsed < self.config.min_interval_sec:
            self._prev_gray = gray
            return False, ""

        if self._prev_gray is None:
            self._prev_gray = gray
            return self._trigger(now, "初始幀")

        # 計算幀差異比例
        diff = cv2.absdiff(self._prev_gray, gray)
        _, thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
        change_ratio = np.count_nonzero(thresh) / thresh.size

        self._prev_gray = gray

        if change_ratio >= self.config.motion_threshold:
            return self._trigger(now, f"偵測到移動 ({change_ratio:.1%})")

        return False, ""

    def _trigger(self, now: float, reason: str) -> tuple[bool, str]:
        self._last_trigger_time = now
        self._trigger_count += 1
        logger.debug(f"[幀選取] 觸發 #{self._trigger_count}：{reason}")
        return True, reason

    @property
    def stats(self) -> dict:
        return {
            "total_frames": self._frame_count,
            "triggered": self._trigger_count,
            "trigger_rate": (
                f"{self._trigger_count / self._frame_count:.1%}"
                if self._frame_count > 0 else "0%"
            ),
        }
