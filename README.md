# 實驗室設備與討論室時段預約系統

雲端運算期末專題（VM 架構版本）。本系統採用雙服務分離設計，將 RESTful Web Service（檔案讀寫）與 Web Application 部署於 Ubuntu 虛擬機器（VM）內，並透過宿主作業系統（Hosted OS）的瀏覽器存取操作。

## 系統架構

```text
Hosted OS Browser (Chrome / Edge)
        │  HTTP (http://localhost:8080)
        ▼  [VirtualBox NAT Port Forwarding 8080 -> 8080]
┌───────────────────────────────────────────────────────┐
│ Ubuntu VM                                             │
│   (2) Web Application (web_app/web_app.py :8080)      │
│           │  REST API (HTTP / JSON, 127.0.0.1:5000)   │
│           ▼                                           │
│   (1) RESTful Web Service (api_service/api_app.py)    │
│           │  File I/O (UTF-8 JSON / Log)              │
│           ▼                                           │
│       api_service/data/                               │
│       ├── items.json     (設備與討論室清單)             │
│       ├── bookings.json  (預約紀錄)                    │
│       └── system.log     (操作軌跡)                    │
└───────────────────────────────────────────────────────┘
```

## VM 環境建置與部署步驟（DIY 重現教學）

### 1. 設定 VirtualBox 連接埠轉發
1. 開啟 VirtualBox → 選取 Ubuntu VM → **設定** → **網路**。
2. 介面卡 1 選擇 **NAT** → 展開「進階」→ 點選 **連接埠轉發**。
3. 新增規則：
   - 名稱：`web-app`
   - 協定：`TCP`
   - 主機連接埠：`8080`
   - 客體連接埠：`8080`

### 2. 安裝必要工具並下載專案
在 Ubuntu VM 終端機執行：

```bash
sudo apt update
sudo apt install -y git python3-venv curl

git clone [https://github.com/c112110226/lab-booking-vm.git](https://github.com/c112110226/lab-booking-vm.git)
cd lab-booking-vm
```

### 3. 建立 Python 虛擬環境並安裝套件

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. 啟動前後端服務（開啟兩個終端機）

**終端機 1 — 啟動 (1) RESTful Web Service（Port 5000）：**
```bash
cd ~/lab-booking-vm
source venv/bin/activate
python3 api_service/api_app.py
```

**終端機 2 — 啟動 (2) Web Application（Port 8080）：**
```bash
cd ~/lab-booking-vm
source venv/bin/activate
python3 web_app/web_app.py
```

## 測試與驗證

### 1. API 獨立測試（在 VM 另開終端機）
```bash
# 查詢設備清單
curl [http://127.0.0.1:5000/api/items](http://127.0.0.1:5000/api/items)

# 新增一筆預約（預期回傳 201 Created）
curl -i -X POST [http://127.0.0.1:5000/api/bookings](http://127.0.0.1:5000/api/bookings) \
  -H "Content-Type: application/json" \
  -d '{"item_id":"E01","user_name":"王小明","date":"2026-12-28","start_time":"14:00","end_time":"16:00","purpose":"量測波形"}'

# 測試重複時段衝突（預期回傳 409 Conflict）
curl -i -X POST [http://127.0.0.1:5000/api/bookings](http://127.0.0.1:5000/api/bookings) \
  -H "Content-Type: application/json" \
  -d '{"item_id":"E01","user_name":"陳小華","date":"2026-12-28","start_time":"15:00","end_time":"17:00","purpose":"測試衝突"}'
```

### 2. Hosted OS 瀏覽器測試
在 Windows / macOS 的 Chrome 或 Edge 開啟：
- 設備總覽與新增預約：`http://localhost:8080/`
- 預約查詢、修改與取消：`http://localhost:8080/bookings`
- 新增／下架項目與系統日誌：`http://localhost:8080/admin`

### 3. 驗證 VM 本機檔案寫入（File Access）
```bash
cat api_service/data/bookings.json
tail -n 20 api_service/data/system.log
```

## REST API 端點一覽

| Method | Endpoint | 說明 |
| :--- | :--- | :--- |
| `GET` | `/api/items` | 查詢項目清單（支援 `?type=equipment` 或 `room`） |
| `POST` | `/api/items` | 新增設備或討論室 |
| `DELETE` | `/api/items/<item_id>` | 下架項目（尚有預約時拒絕刪除，回傳 `409`） |
| `GET` | `/api/bookings` | 查詢預約紀錄（支援 `?item_id=&date=`） |
| `POST` | `/api/bookings` | 新增預約並檢查時段衝突 |
| `PUT` | `/api/bookings/<booking_id>` | 修改預約時段與用途 |
| `DELETE` | `/api/bookings/<booking_id>` | 取消預約 |
| `GET` | `/api/logs` | 查詢 `system.log`（支援 `?limit=50`） |
