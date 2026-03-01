"""
AIoT Vision Framework - Output Handler
支援 Console、Log 檔案、儲存幀、MQTT
"""
import os
import time
import logging
import cv2
import numpy as np
from datetime import datetime
from config import OutputConfig
from llm_analyzer import AnalysisResult

logger = logging.getLogger(__name__)

STATUS_COLORS = {
    "正常": "\033[92m",   # 綠色
    "警告": "\033[93m",   # 黃色
    "危險": "\033[91m",   # 紅色
    "未知": "\033[94m",   # 藍色
}
RESET = "\033[0m"


class OutputHandler:
    def __init__(self, config: OutputConfig):
        self.config = config
        self._file_handler = None
        self._mqtt_client = None

        if config.log_file:
            self._setup_file_logging(config.log_file)

        if config.save_frames:
            os.makedirs(config.frames_dir, exist_ok=True)

        if config.mqtt_enabled:
            self._setup_mqtt()

    def _setup_file_logging(self, log_file: str):
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logging.getLogger().addHandler(fh)
        logger.info(f"日誌寫入：{log_file}")

    def _setup_mqtt(self):
        try:
            import paho.mqtt.client as mqtt
            self._mqtt_client = mqtt.Client()
            self._mqtt_client.connect(
                self.config.mqtt_broker, self.config.mqtt_port, 60
            )
            self._mqtt_client.loop_start()
            logger.info(f"MQTT 連線：{self.config.mqtt_broker}:{self.config.mqtt_port}")
        except ImportError:
            logger.warning("paho-mqtt 未安裝，MQTT 功能停用")
        except Exception as e:
            logger.warning(f"MQTT 連線失敗：{e}")

    def handle(self, result: AnalysisResult, frame: np.ndarray | None = None):
        """處理分析結果，輸出到各目標"""
        ts = datetime.fromtimestamp(result.timestamp).strftime("%H:%M:%S")

        if self.config.console:
            color = STATUS_COLORS.get(result.status, "")
            print(f"\n{'='*60}")
            print(f"[{ts}] {color}【{result.status}】{RESET}")
            print(f"觸發原因: {result.trigger_reason}")
            print(f"分析結果:\n{result.description}")
            print(f"{'='*60}")

        if self.config.save_frames and frame is not None:
            self._save_frame(frame, result)

        if self.config.mqtt_enabled and self._mqtt_client:
            self._publish_mqtt(result)

    def _save_frame(self, frame: np.ndarray, result: AnalysisResult):
        ts = datetime.fromtimestamp(result.timestamp).strftime("%Y%m%d_%H%M%S")
        filename = f"{self.config.frames_dir}/{ts}_{result.status}.jpg"
        cv2.imwrite(filename, frame)
        logger.debug(f"幀已儲存：{filename}")

    def _publish_mqtt(self, result: AnalysisResult):
        import json
        payload = json.dumps(
            {
                "status": result.status,
                "description": result.description,
                "timestamp": result.timestamp,
                "trigger": result.trigger_reason,
            },
            ensure_ascii=False,
        )
        self._mqtt_client.publish(self.config.mqtt_topic, payload)
        logger.debug(f"MQTT 已發布到 {self.config.mqtt_topic}")

    def close(self):
        if self._mqtt_client:
            self._mqtt_client.loop_stop()
            self._mqtt_client.disconnect()
