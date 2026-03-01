"""
AIoT Vision Framework - Main Entry Point

使用方式:
  python main.py                        # 預設設定（Webcam + Claude）
  python main.py --source 0             # 指定攝影機 index
  python main.py --source rtsp://...    # RTSP 串流
  python main.py --source video.mp4     # 影片檔案
  python main.py --mode interval        # 定時模式（每 3 秒分析一次）
  python main.py --no-preview           # 不顯示預覽視窗
  python main.py --save-frames          # 儲存觸發分析的幀
"""
import argparse
import logging
import signal
import sys
import time
import cv2

from config import AppConfig, CameraConfig, FrameSelectorConfig, OutputConfig
from camera import CameraCapture
from frame_selector import FrameSelector
from llm_analyzer import LLMAnalyzer
from output_handler import OutputHandler


def setup_logging(level: str = "INFO"):
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def parse_args():
    p = argparse.ArgumentParser(description="AIoT Vision Framework")
    p.add_argument("--source", default="0", help="攝影機來源 (0, RTSP URL, 影片路徑)")
    p.add_argument(
        "--mode",
        choices=["motion", "interval", "always"],
        default="motion",
        help="幀選取模式",
    )
    p.add_argument("--interval", type=float, default=3.0, help="最短分析間隔（秒）")
    p.add_argument("--no-preview", action="store_true", help="不顯示預覽視窗")
    p.add_argument("--save-frames", action="store_true", help="儲存觸發分析的幀")
    p.add_argument("--mqtt", action="store_true", help="啟用 MQTT 輸出")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING"])
    p.add_argument("--prompt", default=None, help="自訂分析提示詞")
    return p.parse_args()


def build_config(args) -> AppConfig:
    source = args.source
    try:
        source = int(source)  # 嘗試轉為整數 (webcam index)
    except ValueError:
        pass  # 保持字串 (RTSP / 路徑)

    cfg = AppConfig()
    cfg.camera.source = source
    cfg.frame_selector.mode = args.mode
    cfg.frame_selector.min_interval_sec = args.interval
    cfg.output.save_frames = args.save_frames
    cfg.output.mqtt_enabled = args.mqtt
    cfg.show_preview = not args.no_preview

    if args.prompt:
        cfg.llm.user_prompt = args.prompt

    return cfg


def run(config: AppConfig):
    logger = logging.getLogger("main")

    camera = CameraCapture(config.camera)
    selector = FrameSelector(config.frame_selector)
    analyzer = LLMAnalyzer(config.llm)
    output = OutputHandler(config.output)

    running = True

    def handle_signal(sig, frame):
        nonlocal running
        logger.info("收到中斷信號，準備結束...")
        running = False

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    print("\n=== AIoT Vision Framework 啟動 ===")
    print(f"  攝影機來源  : {config.camera.source}")
    print(f"  幀選取模式  : {config.frame_selector.mode}")
    print(f"  分析模型    : {config.llm.model}")
    print(f"  預覽視窗    : {'開啟' if config.show_preview else '關閉'}")
    print("  按 Ctrl+C 或關閉視窗以結束\n")

    if not camera.open():
        sys.exit(1)

    try:
        while running:
            ret, frame = camera.read_frame()
            if not ret:
                logger.warning("無法讀取幀，結束")
                break

            # 智慧幀選取
            should_send, reason = selector.should_analyze(frame)

            if should_send:
                try:
                    result = analyzer.analyze(frame, reason)
                    output.handle(result, frame)

                    # 在預覽視窗上疊加狀態資訊
                    if config.show_preview:
                        _draw_overlay(frame, result)

                except Exception as e:
                    logger.error(f"LLM 分析失敗：{e}")

            if config.show_preview:
                cv2.imshow("AIoT Vision", frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q") or cv2.getWindowProperty("AIoT Vision", cv2.WND_PROP_VISIBLE) < 1:
                    running = False

    finally:
        camera.close()
        output.close()
        if config.show_preview:
            cv2.destroyAllWindows()

        stats = selector.stats
        print(f"\n=== 執行統計 ===")
        print(f"  總幀數     : {stats['total_frames']}")
        print(f"  分析次數   : {stats['triggered']} (觸發率 {stats['trigger_rate']})")
        print(f"  API 呼叫數 : {analyzer.call_count}")
        print("================\n")


def _draw_overlay(frame, result):
    """在幀上疊加分析結果"""
    STATUS_BGR = {
        "正常": (0, 200, 0),
        "警告": (0, 200, 255),
        "危險": (0, 0, 220),
        "未知": (200, 200, 0),
    }
    color = STATUS_BGR.get(result.status, (200, 200, 200))
    label = f"[{result.status}]"
    cv2.putText(frame, label, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)

    # 顯示前 60 字元的描述
    short_desc = result.description[:60].replace("\n", " ")
    cv2.putText(frame, short_desc, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)


if __name__ == "__main__":
    args = parse_args()
    setup_logging(args.log_level)
    config = build_config(args)
    run(config)
