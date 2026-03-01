# AIoT Vision Framework

一個以 AIoT 為出發點的通用視覺分析框架，整合 **OpenCV** 攝影機串流與 **Claude Vision API**，支援即時影像分析、智慧幀選取、Web Dashboard 儀表板與多元輸出。

---

## 功能特色

- **即時攝影機串流**：支援 Webcam、RTSP 網路串流、本機影片檔案
- **智慧幀選取**：偵測畫面變化才觸發分析，大幅降低 API 呼叫成本
- **Claude Vision API**：使用 `claude-sonnet-4-6` 進行影像語意分析
- **狀態分類**：自動解析 `正常 / 警告 / 危險` 三級狀態
- **Web Dashboard**：FastAPI + WebSocket 即時儀表板，MJPEG 串流 + 歷史紀錄
- **多元輸出**：Console 彩色輸出、日誌檔、幀儲存、MQTT（選用）

---

## 專案結構

```
aiot_vision/
├── config.py            # 所有設定參數（dataclass）
├── camera.py            # OpenCV 攝影機模組
├── frame_selector.py    # 智慧幀選取邏輯
├── llm_analyzer.py      # Claude Vision API 整合
├── output_handler.py    # 輸出：Console / Log / 幀儲存 / MQTT
├── main.py              # CLI 模式入口
├── dashboard_app.py     # Web Dashboard 入口（FastAPI）
├── templates/
│   └── index.html       # 深色主題儀表板 UI
└── requirements.txt     # 套件需求
```

---

## 系統架構

### CLI 模式

```
攝影機 (OpenCV)
    │
    ▼
FrameSelector          ← 偵測畫面變化（差異比例 > 2% 或超過最大間隔）
    │ 觸發
    ▼
LLMAnalyzer            ← 壓縮為 JPEG base64，呼叫 Claude Vision API
    │ 回傳結果
    ▼
OutputHandler          ← Console / Log 檔 / 儲存幀 / MQTT
```

### Web Dashboard 模式

```
Camera Thread                        asyncio (FastAPI)
    │                                       │
    ├─ OpenCV 讀幀                          ├─ GET /           → index.html
    ├─ FrameSelector 判斷                   ├─ GET /video_feed → MJPEG 串流
    ├─ Claude API 分析                      ├─ WS  /ws         → 推播分析結果
    └─ run_coroutine_threadsafe ──────────► └─ broadcast()    → 所有瀏覽器客戶端
```

---

## 安裝

**Python 版本需求：Python 3.11+**

```bash
pip install -r requirements.txt
```

**設定 API Key：**

```bash
export ANTHROPIC_API_KEY='your-key-here'
```

---

## 使用方式

### CLI 模式

```bash
# 基本使用（預設 Webcam）
python main.py

# 指定 RTSP 網路攝影機
python main.py --source rtsp://192.168.1.100/stream

# 分析本機影片檔案
python main.py --source video.mp4

# 固定間隔模式，每 5 秒分析一次
python main.py --mode interval --interval 5

# 儲存觸發分析的幀圖片
python main.py --save-frames

# 啟用 MQTT 輸出
python main.py --mqtt

# 自訂分析提示詞
python main.py --prompt "監控工廠產線，偵測人員進入危險區域"

# 關閉預覽視窗（適合無顯示器的邊緣裝置）
python main.py --no-preview
```

### Web Dashboard 模式

```bash
python dashboard_app.py
```

開啟瀏覽器前往 **http://localhost:8000**

```bash
# 指定攝影機與埠號
python dashboard_app.py --source 0 --port 8080

# RTSP 串流 + 定時模式
python dashboard_app.py --source rtsp://192.168.1.100/stream --mode interval --interval 5

# 自訂分析提示詞
python dashboard_app.py --prompt "這是倉庫監控，請偵測是否有人員或可疑物品"
```

---

## CLI 參數說明

### `main.py`

| 參數 | 預設值 | 說明 |
|------|--------|------|
| `--source` | `0` | 攝影機來源（整數 index / RTSP URL / 影片路徑） |
| `--mode` | `motion` | 幀選取模式：`motion` / `interval` / `always` |
| `--interval` | `3.0` | 最短分析間隔（秒） |
| `--no-preview` | 關閉 | 不顯示 OpenCV 預覽視窗 |
| `--save-frames` | 關閉 | 儲存每次觸發分析的幀 |
| `--mqtt` | 關閉 | 啟用 MQTT 輸出 |
| `--prompt` | 內建 | 自訂傳給 Claude 的分析提示詞 |
| `--log-level` | `INFO` | 日誌等級：`DEBUG` / `INFO` / `WARNING` |

### `dashboard_app.py`

| 參數 | 預設值 | 說明 |
|------|--------|------|
| `--source` | `0` | 攝影機來源 |
| `--mode` | `motion` | 幀選取模式 |
| `--interval` | `5.0` | 最短分析間隔（秒） |
| `--host` | `0.0.0.0` | 伺服器監聽 IP |
| `--port` | `8000` | 伺服器監聽埠 |
| `--prompt` | 內建 | 自訂分析提示詞 |
| `--log-level` | `INFO` | 日誌等級 |

---

## 幀選取模式說明

| 模式 | 觸發條件 | 適用場景 |
|------|----------|----------|
| `motion` | 畫面變化 > 2%，或超過最長間隔（預設 30s）強制觸發 | 一般監控、省 API 成本（推薦） |
| `interval` | 每隔固定秒數觸發一次 | 定期巡檢、農業監測 |
| `always` | 每幀都送分析（謹慎使用）| 測試與開發 |

---

## Web Dashboard 功能

| 區塊 | 說明 |
|------|------|
| LIVE FEED | MJPEG 即時串流（~30fps），底部顯示彩色狀態徽章 |
| 最新分析結果 | Claude 回傳的完整描述，有新結果時淡入動畫 |
| Stats Cards | 總幀數 / API 呼叫次數 / 觸發率，即時更新 |
| 歷史紀錄 | 最近 20 筆，依狀態色碼（綠 / 黃 / 紅），WebSocket 推播 |
| 危險警示 | 危險狀態下，徽章顯示紅色脈衝動畫 |
| 自動重連 | WebSocket 斷線後自動重試（指數退避） |

---

## 狀態輸出範例

```
============================================================
[14:35:22] 【警告】
觸發原因: 偵測到移動 (8.3%)
分析結果:
[狀態: 警告] 畫面中出現一名人員正在靠近機台，
建議確認是否為授權人員進入操作區域。
============================================================
```

---

## MQTT 輸出格式

啟用 `--mqtt` 後，每次分析結果會以 JSON 格式發布到 `aiot/vision/result`：

```json
{
  "status": "警告",
  "description": "[狀態: 警告] 畫面中出現...",
  "timestamp": 1709123456.789,
  "trigger": "偵測到移動 (8.3%)"
}
```

安裝 MQTT 支援：

```bash
pip install paho-mqtt
```

---

## 應用場景

| 場景 | 建議設定 |
|------|----------|
| 智慧工廠監控 | `--mode motion` + `--mqtt` |
| 農業作物巡檢 | `--mode interval --interval 60` |
| 門禁訪客辨識 | `--mode motion --save-frames` |
| 倉庫異常偵測 | `dashboard_app.py` + 自訂 prompt |
| 邊緣裝置部署 | `--no-preview --mode motion` |

---

## 延伸開發

- **告警通知**：在 `output_handler.py` 新增 LINE Notify / Email 呼叫
- **自訂提示詞**：透過 `--prompt` 針對特定場景調整分析邏輯
- **多攝影機**：多開實例並使用不同 MQTT topic 彙整結果
- **資料庫紀錄**：在 `output_handler.py` 新增寫入 SQLite / InfluxDB
