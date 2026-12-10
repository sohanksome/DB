# Mini THSR 高鐵訂票系統

資料庫系統期末專題（第 23 組）。以課程提供的範本為基礎，使用 Flask + PostgreSQL 實作高鐵訂票系統：車站與車次查詢、區間座位判斷、訂票（含多張票、座位偏好、連號）、訂單查詢與取消，並以交易與列鎖處理併發。`docker compose up` 一個指令即可啟動資料庫、後端與前端。

## Teammate Setup (English)

Step-by-step guide to run the project on your own computer. Every member should be able to do this before the demo.

### 1. Install the tools (once)

1. **Git**: <https://git-scm.com/downloads>
2. **WSL 2** (Windows only): open **PowerShell as Administrator**, run `wsl --install`, then **restart** the computer.
3. **Docker Desktop**: <https://www.docker.com/products/docker-desktop/>
   - Windows: pick **AMD64** for Intel/AMD CPUs (ARM64 only for Snapdragon laptops), and choose **WSL 2** (not Docker VMM) during setup.
   - Open Docker Desktop and wait until the bottom-left corner says **Engine running**.

### 2. Download and start the project

```bash
git clone https://github.com/sohanksome/DB
cd DB
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
docker compose up -d --build
```

The first start downloads images and takes a few minutes. Then open:

| What | URL |
| --- | --- |
| Website | <http://localhost:8080> |
| Backend API (example) | <http://localhost:8000/stations> |

If the website shows **502 Bad Gateway**, the backend is still starting; wait a few seconds and reload.

### 3. Use the website

1. Choose a user in **Current User** (top right).
2. **Train Search**: date between 2026-12-01 and 2027-01-31, departure and arrival stations → **Search Trains**.
3. **Book This Train** → number of tickets, `window`/`aisle` (1 ticket) or **Adjacent Seats** (2–5 tickets) → **Confirm Booking**.
4. **Booking Overview** → **Search Bookings** lists all your bookings (including cancelled ones).
5. Open a booking → **Cancel Booking** releases its seats.

The **Load Example…** buttons only show fake template data; ignore them.

### 4. Stop, reset, after code changes

| Command (run in the project folder) | Effect |
| --- | --- |
| `docker compose down` | Stop; bookings are kept |
| `docker compose down -v` | Stop and **delete all bookings**; next start re-imports `data/*.csv` |
| `docker compose up -d --build` | Start again (also after changing backend/frontend code) |
| `docker compose down -v && docker compose up -d --build` | Needed after changing `schema/schema.sql`, `db_init.py` or the CSVs |
| `docker compose logs -f backend` | Watch backend logs / Python errors |

### 5. Run the official public tests

Use a WSL (Ubuntu) or macOS/Linux terminal, with the project **stopped** (`docker compose down -v`) so ports 8000/8080 are free:

```bash
git clone -c core.autocrlf=false https://github.com/jason-lin-91/mini-thsr-public-tests
cd mini-thsr-public-tests
cp /path/to/DB_Final_Group23.zip .    # the submission zip; from WSL, C:\ is /mnt/c/
bash grade_team.sh DB_Final_Group23.zip
```

Expected result: `總分 10/10`. `-c core.autocrlf=false` matters on Windows: otherwise the test scripts get Windows line endings and fail inside the Linux test container.

### 6. Open the website on someone else's computer (same Wi-Fi)

While the project runs on computer A, others on the same network can open `http://<A's local IP>:8080` (find it with `ipconfig` → IPv4 Address). If it does not load, Windows Firewall on A is blocking port 8080. Everyone then shares A's database.

### Troubleshooting

| Problem | Fix |
| --- | --- |
| `docker` is not recognized | Open Docker Desktop and wait for **Engine running**; open a new terminal |
| Docker installer: "Unknown publisher" (SmartScreen) | The download is corrupted; delete it and download again. Do not click "Run anyway" |
| WSL: "virtualization is not enabled" | Restart after `wsl --install`; if it persists, enable Intel VT-x / AMD SVM in BIOS |
| `port is already allocated` | Something else uses 8000/8080/5432: `docker ps`, then `docker compose down` in the other project |
| Changes to schema/CSV have no effect | The database is only initialised once: `docker compose down -v` then start again |

## 專案內容

```text
.
├── frontend/                 # HTML、CSS、JavaScript 與 Nginx 容器
├── backend/                  # Flask + psycopg 後端範例
├── data/                     # 課程提供的 CSV
├── schema/schema.sql         # 資料庫建表 SQL
├── docker-compose.yml        # 一鍵啟動設定
└── .env.example              # 本機環境設定範本
```

實作範圍：

- 後端（Flask + psycopg 3，手寫參數化 SQL，無 ORM）完成規格書全部 API：`GET /users`、`GET /stations`、`GET /schedules`、`GET /seats`、`POST /bookings`、`GET /bookings`、`POST /bookings/{booking_id}/cancel`。
- 基本功能 B1–B6 與進階功能 A1–A4（多張票、併發、靠窗／走道偏好、連號）。
- `db-init` 建表並從 `data/` 匯入三份 CSV（不寫死任何車站、車次或使用者）。
- 前端四個頁面皆已透過 Nginx 串接正式 API。

## 環境需求

建議使用以下環境：

- Windows 10/11、macOS 或常見 Linux 發行版
- Docker Desktop，或 Docker Engine 搭配 Docker Compose v2
- 可使用 `docker compose` 指令的終端機
- Chrome、Edge、Firefox 等現代瀏覽器

不需要在主機安裝 Python、PostgreSQL、Nginx 或前端套件。

啟動前請確認以下連接埠未被其他程式占用：

| 連接埠 | 服務 |
| --- | --- |
| `8080` | 前端網頁 |
| `8000` | 後端 API |
| `5432` | PostgreSQL |

## 一鍵啟動

第一次使用時，先在專案根目錄建立本機 `.env`。

Linux/macOS：

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

`.env` 只供本機使用且已被 Git 忽略，請勿提交真實帳號或密碼。接著執行：

```bash
docker compose up --build
```

第一次執行會下載映像並建立容器，因此可能需要幾分鐘。看到服務啟動後，開啟：

- 前端：<http://localhost:8080>
- 後端 Users API：<http://localhost:8000/users>

Nginx 會將前端的 `/users` 請求代理到後端，因此右上角使用者選單會載入 CSV 中的使用者。車站、車次與訂票尚未串接正式 API；首頁的 **Load Example Stations and Trains** 只用來預覽畫面。

## 停止與重置

在執行中的終端機按 `Ctrl+C`，再執行：

```bash
docker compose down
```

PostgreSQL 資料保存在 Docker volume。若要刪除資料並從 CSV 重新初始化：

```bash
docker compose down -v
docker compose up --build
```

`down -v` 會刪除本專案的資料庫 volume，請勿用在需要保留訂單資料的環境。

## 常用檢查

查看容器狀態：

```bash
docker compose ps
```

查看所有服務日誌：

```bash
docker compose logs -f
```

直接測試後端，不需要經過前端或 Nginx：

```bash
curl http://localhost:8000/users
```

## 設計說明

### 資料表（`schema/schema.sql`）

| 資料表 | 主鍵 | 說明 |
| --- | --- | --- |
| `users` | `user_id` | 使用者（`users.csv`） |
| `stations` | `station_id` | 車站，`seq` 為由北到南順序（UNIQUE） |
| `trains` | `train_no` | 車次、方向（`S`/`N`）、車廂數 |
| `train_days` | `(train_no, weekday)` | 行駛星期，`1`=週一 … `7`=週日（拆自 `days` 欄） |
| `train_stops` | `(train_no, station_id)` | 停靠站與時刻；`stop_seq` 為**行駛方向**上的停靠序號（UNIQUE per train） |
| `seats` | `(train_no, car_no, row_no, seat_letter)` | 依車廂數產生：每節 4 排 × A–E = 20 席 |
| `train_runs` | `(train_no, run_date)` | 某車次某日的「班次」，作為併發控制的鎖定列 |
| `bookings` | `booking_id`（`B000001`…） | 訂單：使用者、車次、日期、起訖站、票數、偏好、連號、狀態 |
| `tickets` | `(booking_id, car_no, row_no, seat_letter)` | 車票：一張票一個座位 |

`timetable.csv` 不符合 1NF／3NF（一列混合行駛日、車廂數與所有站的時刻），匯入時拆成 `trains`、`train_days`、`train_stops`、`seats`。

**區間判斷**：每張票存 `segment = int4range(起站 stop_seq, 迄站 stop_seq)`，為半開區間 `[a, b)`。兩張票衝突 ⇔ 同車次、同日期、同座位、`segment && segment`（重疊）且皆有效。因為是半開區間，臺北→臺中 與 臺中→左營 不重疊，同一座位可以在臺中「下車即上車」。北上車的 `stop_seq` 也是依行駛方向編號，所以南下北上用同一套判斷。

**刻意的冗餘**：`tickets` 重複存 `train_no`、`travel_date`、`segment`、`active`，目的是讓資料庫用 **exclusion constraint**（`EXCLUDE USING gist (... segment WITH &&) WHERE (active)`）直接拒絕超賣，作為應用程式鎖之外的最後防線。`(booking_id, train_no, travel_date)` 以外鍵指向 `bookings`，確保不會不一致；`segment`／`active` 只在建立或取消訂單的同一交易內寫入。

### 交易與併發控制

建立訂單（`backend/app/services/booking_service.py`）在單一交易中進行：

```text
BEGIN
  INSERT train_runs (train_no, date) ON CONFLICT DO NOTHING
  SELECT ... FROM train_runs WHERE ... FOR UPDATE     -- 取得該車次該日的排他鎖
  查詢此區間的空位
  選位；不足則 409 → ROLLBACK（不留下任何占位）
  INSERT bookings、INSERT tickets
COMMIT                                                -- 釋放鎖
```

- 同一車次同一天的訂票／取消會依序取得同一列的鎖，因此不會有兩筆交易同時看到同一個空位（避免 lost update／超賣）。不同車次或日期鎖不同列，可平行處理。
- 使用 PostgreSQL 預設的 READ COMMITTED：取得鎖之後的查詢會看到前一筆交易已提交的結果。
- 多張票（A1、A2）在同一交易內全部寫入，失敗則整筆 ROLLBACK，達成 all-or-nothing。
- 取消訂單先 `SELECT ... FOR UPDATE` 鎖住該訂單，再鎖 `train_runs`，將 `bookings.status` 設為 `cancelled`、`tickets.active` 設為 `false`；訂單與座位紀錄保留供查詢。兩個交易的取鎖順序不會形成循環，不會死結。

### 選位規則

1. 區間空位數 < 票數 → `409 NO_SEAT`
2. 指定 `preference`（僅單張）：`window` = A/E，`aisle` = C/D；沒有符合的空位 → `409 NO_PREFERENCE`
3. `adjacent: true`（2–5 張）：同車廂、同排、字母連續（C、D 跨走道視為相鄰）；找不到 → `409 NO_ADJACENT_SEATS`
4. 未要求連號的多張票：仍優先配連號，沒有才配任意空位。

### API 錯誤處理

所有錯誤皆為 `{"error": {"code": ..., "message": ...}}`：`400 INVALID_JSON`、`422 INVALID_PARAMETER`（缺欄位、格式錯、使用者／車站不存在、未停靠或方向錯誤、`seat_count` 超出 1–5、`preference` 非 window/aisle/null、多張帶 preference、單張帶 adjacent）、`404 NOT_FOUND`（車次不存在或當天不行駛、取消時找不到該使用者的訂單）、`409`（`NO_SEAT`、`NO_PREFERENCE`、`NO_ADJACENT_SEATS`、`ALREADY_CANCELLED`）。營運期間為 2026-12-01 至 2027-01-31（`SERVICE_START`／`SERVICE_END` 可由 `.env` 調整），期間外查詢車次回傳空列表、查座位與訂票回 404。

### 測試

依 [mini-thsr-public-tests](https://github.com/jason-lin-91/mini-thsr-public-tests) 的說明：

```bash
docker compose down -v && docker compose up -d --build
bash tests/test.sh http://localhost:8000      # 在測資 repo 內執行
```
