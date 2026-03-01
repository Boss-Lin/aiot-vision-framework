"""
AIoT Vision Framework - Configuration
"""
import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CameraConfig:
    source: int | str = 0          # 0=webcam, or RTSP URL / file path
    width: int = 640
    height: int = 480
    fps: int = 30


@dataclass
class FrameSelectorConfig:
    mode: str = "motion"           # "motion" | "interval" | "always"
    motion_threshold: float = 0.02 # 畫面變化超過 2% 才觸發
    min_interval_sec: float = 3.0  # 兩次分析最短間隔（秒）
    max_interval_sec: float = 30.0 # 最長強制分析間隔（秒）


@dataclass
class LLMConfig:
    api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 1024
    system_prompt: str = (
        "你是一個部署在 AIoT 裝置上的視覺分析助理。"
        "請簡潔地描述畫面中的情況，標記異常或需要注意的事項。"
        "回答使用繁體中文，格式：[狀態: 正常/警告/危險] 描述。"
    )
    user_prompt: str = "請分析這張影像，描述畫面內容並判斷是否有異常。"


@dataclass
class OutputConfig:
    console: bool = True
    log_file: Optional[str] = "aiot_vision.log"
    save_frames: bool = False        # 是否儲存觸發分析的幀
    frames_dir: str = "captured_frames"
    mqtt_enabled: bool = False
    mqtt_broker: str = "localhost"
    mqtt_port: int = 1883
    mqtt_topic: str = "aiot/vision/result"


@dataclass
class AppConfig:
    camera: CameraConfig = field(default_factory=CameraConfig)
    frame_selector: FrameSelectorConfig = field(default_factory=FrameSelectorConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    show_preview: bool = True        # 是否顯示即時預覽視窗
