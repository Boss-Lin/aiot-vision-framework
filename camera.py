"""
AIoT Vision Framework - Camera Module
支援 Webcam、RTSP 串流、影片檔案
"""
import cv2
import logging
from typing import Generator, Optional
from config import CameraConfig

logger = logging.getLogger(__name__)


class CameraCapture:
    def __init__(self, config: CameraConfig):
        self.config = config
        self.cap: Optional[cv2.VideoCapture] = None

    def open(self) -> bool:
        self.cap = cv2.VideoCapture(self.config.source)
        if not self.cap.isOpened():
            logger.error(f"無法開啟攝影機來源: {self.config.source}")
            return False

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.config.fps)

        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        logger.info(f"攝影機已開啟，解析度: {actual_w}x{actual_h}")
        return True

    def read_frame(self):
        """讀取單幀，返回 (success, frame)"""
        if self.cap is None or not self.cap.isOpened():
            return False, None
        return self.cap.read()

    def stream(self) -> Generator:
        """持續產生幀的 generator"""
        if not self.open():
            return
        try:
            while True:
                ret, frame = self.cap.read()
                if not ret:
                    logger.warning("讀取幀失敗，嘗試重新連接...")
                    break
                yield frame
        finally:
            self.close()

    def close(self):
        if self.cap and self.cap.isOpened():
            self.cap.release()
            logger.info("攝影機已關閉")

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *_):
        self.close()
