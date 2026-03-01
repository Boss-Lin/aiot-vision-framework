"""
AIoT Vision Framework - Web Dashboard
FastAPI + WebSocket 即時視覺分析儀表板

使用方式:
  python dashboard_app.py
  python dashboard_app.py --source rtsp://192.168.1.100/stream
  python dashboard_app.py --port 8080 --mode interval --interval 5
"""
import argparse
import asyncio
import logging
import threading
import time
from collections import deque
from pathlib import Path
from threading import Lock

import cv2
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse

from camera import CameraCapture
from config import AppConfig, CameraConfig, FrameSelectorConfig, LLMConfig, OutputConfig
from frame_selector import FrameSelector
from llm_analyzer import LLMAnalyzer

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# 共用狀態（camera thread ↔ asyncio web server）
# ─────────────────────────────────────────────
class AppState:
    def __init__(self):
        self.latest_frame = None          # 最新幀（numpy array）
        self.frame_lock = Lock()
        self.analysis_history: deque = deque(maxlen=30)
        self.stats = {
            "total_frames": 0,
            "api_calls": 0,
            "trigger_rate": "0%",
            "last_status": "等待中",
        }
        self.running = True
        self.loop: asyncio.AbstractEventLoop | None = None


state = AppState()
app_config: AppConfig = AppConfig()   # 由 main() 注入


# ─────────────────────────────────────────────
# WebSocket 連線管理
# ─────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self._clients: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        async with self._lock:
            self._clients.append(ws)
        logger.info(f"WebSocket 連線，目前客戶端數: {len(self._clients)}")

    async def disconnect(self, ws: WebSocket):
        async with self._lock:
            self._clients = [c for c in self._clients if c != ws]
        logger.info(f"WebSocket 斷線，剩餘客戶端數: {len(self._clients)}")

    async def broadcast(self, data: dict):
        if not self._clients:
            return
        dead: list[WebSocket] = []
        async with self._lock:
            clients = list(self._clients)
        for ws in clients:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(ws)


manager = ConnectionManager()


def _broadcast_from_thread(data: dict):
    """在 camera thread 中安全地廣播到 asyncio loop"""
    if state.loop and state.loop.is_running():
        asyncio.run_coroutine_threadsafe(manager.broadcast(data), state.loop)


# ─────────────────────────────────────────────
# Camera 背景執行緒
# ─────────────────────────────────────────────
def camera_loop():
    camera = CameraCapture(app_config.camera)
    selector = FrameSelector(app_config.frame_selector)

    try:
        analyzer = LLMAnalyzer(app_config.llm)
    except ValueError as e:
        logger.error(str(e))
        state.running = False
        return

    if not camera.open():
        state.running = False
        return

    logger.info("Camera loop 啟動")
    try:
        while state.running:
            ret, frame = camera.read_frame()
            if not ret:
                logger.warning("讀取幀失敗")
                time.sleep(0.1)
                continue

            # 更新最新幀供 MJPEG 串流使用
            with state.frame_lock:
                state.latest_frame = frame

            state.stats["total_frames"] += 1

            # 智慧幀選取判斷
            should_send, reason = selector.should_analyze(frame)
            if not should_send:
                continue

            try:
                result = analyzer.analyze(frame, reason)

                result_dict = {
                    "status": result.status,
                    "description": result.description,
                    "trigger": result.trigger_reason,
                    "timestamp": result.timestamp,
                }
                state.analysis_history.appendleft(result_dict)

                sel_stats = selector.stats
                state.stats.update({
                    "api_calls": analyzer.call_count,
                    "trigger_rate": sel_stats["trigger_rate"],
                    "last_status": result.status,
                })

                # 廣播到所有 WebSocket 客戶端
                _broadcast_from_thread({
                    "type": "analysis",
                    "data": result_dict,
                    "stats": state.stats,
                })

            except Exception as e:
                logger.error(f"LLM 分析失敗: {e}")
    finally:
        camera.close()
        logger.info("Camera loop 結束")


# ─────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────
app = FastAPI(title="AIoT Vision Dashboard")


@app.on_event("startup")
async def startup():
    state.loop = asyncio.get_event_loop()
    t = threading.Thread(target=camera_loop, daemon=True)
    t.start()
    logger.info("Dashboard 啟動完成")


@app.on_event("shutdown")
async def shutdown():
    state.running = False


@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = Path(__file__).parent / "templates" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/video_feed")
async def video_feed():
    """MJPEG 即時串流"""
    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


async def _mjpeg_generator():
    while state.running:
        frame = None
        with state.frame_lock:
            if state.latest_frame is not None:
                frame = state.latest_frame.copy()

        if frame is not None:
            _, buffer = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75]
            )
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + buffer.tobytes()
                + b"\r\n"
            )

        await asyncio.sleep(0.033)  # ~30 fps


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    # 連線後立即推送當前歷史與統計
    if state.analysis_history:
        await ws.send_json({
            "type": "init",
            "history": list(state.analysis_history),
            "stats": state.stats,
        })
    try:
        while True:
            await ws.receive_text()   # 保持連線（接受 ping）
    except WebSocketDisconnect:
        await manager.disconnect(ws)


@app.get("/api/history")
async def api_history():
    return {"history": list(state.analysis_history)}


@app.get("/api/stats")
async def api_stats():
    return state.stats


# ─────────────────────────────────────────────
# CLI Entry Point
# ─────────────────────────────────────────────
def parse_args():
    p = argparse.ArgumentParser(description="AIoT Vision Dashboard")
    p.add_argument("--source", default="0", help="攝影機來源 (0, RTSP URL, 影片路徑)")
    p.add_argument("--mode", choices=["motion", "interval", "always"], default="motion")
    p.add_argument("--interval", type=float, default=5.0, help="最短分析間隔（秒）")
    p.add_argument("--host", default="0.0.0.0", help="監聽 IP")
    p.add_argument("--port", type=int, default=8000, help="監聽埠")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING"])
    p.add_argument("--prompt", default=None, help="自訂分析提示詞")
    return p.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    source = args.source
    try:
        source = int(source)
    except ValueError:
        pass

    app_config.camera = CameraConfig(source=source)
    app_config.frame_selector = FrameSelectorConfig(
        mode=args.mode,
        min_interval_sec=args.interval,
    )
    if args.prompt:
        app_config.llm.user_prompt = args.prompt

    print(f"\n=== AIoT Vision Dashboard ===")
    print(f"  攝影機: {source}")
    print(f"  模式  : {args.mode} (間隔 {args.interval}s)")
    print(f"  網址  : http://{args.host}:{args.port}")
    print("=============================\n")

    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level.lower())


if __name__ == "__main__":
    main()
