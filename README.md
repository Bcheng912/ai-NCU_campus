# 校園 AI 助理 — NCU Smart Campus AI Agent

結合 **生成式 AI Agent、互動式校園地圖與任務導引** 的中央大學校園生活平台。
使用者用一句話描述需求，Agent 會選擇工具查詢校園知識庫，回傳結構化 JSON，前端據此移動地圖、顯示建築物資訊卡、任務步驟卡與資料來源。

> ⚠ **資料聲明**：目前所有行政流程、處室、空間屬性皆為 **示範資料（data_status: demo）**，尚未經官方驗證，介面上會以「示範資料」標籤與警示呈現。建築物座標取自 OpenStreetMap（© OpenStreetMap contributors），尚待實地確認。本系統未串接任何校方 API、未取得校方授權，也不會登入校務系統或代為送出申請。

---

## 1. 企劃書分析 → 功能範圍

| 企劃書 P0 需求 | 實作方式 | 狀態 |
|---|---|---|
| 可正常開啟的網頁介面 | React + Vite + Tailwind，響應式（桌機左右分欄／手機上下） | ✅ |
| 互動式校園地圖 | Leaflet + OpenStreetMap，標記可點擊、可搜尋建築物 | ✅ |
| ≥3 個具詳細資料的建築物 | 行政大樓、總圖書館、教學研究綜合大樓、大禮堂（示範資料） | ✅ |
| AI 自然語言問答 | Claude 工具呼叫 Agent（`claude-opus-5-5`）；無金鑰時用離線示範 Agent | ✅ |
| 校園知識庫檢索（RAG） | 字元 bigram TF-IDF + 關鍵字加權，離線、可解釋 | ✅ |
| 回覆顯示官方資訊來源 | 每筆來源顯示名稱、網址、資料狀態、最後確認日期 | ✅ |
| AI 結果與地圖連動 | 回傳 `building_id` → 地圖 flyTo＋高亮＋開啟資訊卡 | ✅ |
| ≥2 種行政事務任務導引 | 學生證補辦、自行車證申請（步驟卡片，步驟只來自知識庫） | ✅ |
| 錯誤處理與資料不足提示 | 輸入驗證、後端錯誤訊息＋重試、LLM 失敗自動備援、`insufficient_info` | ✅ |
| P1：情境式空間推薦、對話內短期記憶 | `recommend_campus_place`＋前端傳送近 10 輪對話 | ✅（提前完成） |
| P1：多步驟任務整合、搜尋紀錄 | — | 未做 |

## 2. 系統架構

```
瀏覽器 (React + Leaflet)
   │  POST /api/chat {message, history}
   ▼
FastAPI 後端 ─── API Key 只在這裡（backend/.env）
   │
   ├─ AI Agent（Claude 工具呼叫迴圈，agent_llm.py）
   │     意圖判斷 → 選工具 → 執行 → 整合 → 呼叫 respond_to_user 回傳結構化結果
   │     （無金鑰或 LLM 失敗時 → 離線示範 Agent agent_mock.py，用同一組工具）
   │
   ├─ Tools（tools.py）
   │     search_campus_info · get_building_info · find_service_location · recommend_campus_place
   │
   ├─ RAG 檢索（retriever.py）  ← knowledge.json
   ├─ 結構化資料（data_store.py）← buildings.json / places.json
   │
   └─ 防幻覺護欄（response_builder.py）
         · 不存在的 building / doc / place ID 一律丟棄
         · 任務步驟只從知識庫帶出，不採用模型自行生成的步驟
         · 引用示範資料 → status = needs_verification ＋ 警示文字
```

**為什麼用手寫的工具呼叫迴圈**：每次工具呼叫都會記錄並顯示在介面的「AI Agent 執行過程」，方便課堂與競賽展示 Agent 如何思考；最後的 `respond_to_user` 工具（`strict: true` JSON Schema）讓模型輸出固定格式，前端才能可靠地控制地圖。

### 回傳 JSON 格式（`/api/chat`）

```json
{
  "intent": "task_guide",
  "answer": "理解您的需求：自行車證申請 …",
  "locations": [{"building_id": "administration", "building_name": "行政大樓", "lat": 24.968, "lng": 121.195, "data_status": "demo"}],
  "steps": [{"title": "確認申請資格與規定", "description": "…"}],
  "sources": [{"id": "kb_bike_permit", "title": "自行車證申請（示範流程）", "url": "https://www.ncu.edu.tw/", "data_status": "demo", "last_verified": null}],
  "places": [],
  "status": "needs_verification",
  "follow_up_question": null,
  "data_notice": "本回覆引用的校園資料為『示範資料』…",
  "tool_calls": [{"name": "search_campus_info", "input": {"query": "…"}, "ok": true, "summary": "找到 1 筆：…"}],
  "mode": "anthropic"
}
```

`status`：`ok` ｜ `needs_verification`（用到示範資料）｜ `insufficient_info`（知識庫查無資料）｜ `error`
`mode`：`openrouter` ｜ `anthropic` ｜ `foundry` ｜ `mock`（離線示範）｜ `mock_fallback`（LLM 失敗後備援）

## 3. 專案結構

```
AI NCU/
├─ backend/
│  ├─ app/
│  │  ├─ main.py             FastAPI 路由、錯誤處理、提供前端靜態檔
│  │  ├─ config.py           環境變數設定
│  │  ├─ agent_llm.py        Claude 工具呼叫 Agent
│  │  ├─ agent_mock.py       離線示範 Agent
│  │  ├─ tools.py            4 個查詢工具 + respond_to_user 定義
│  │  ├─ retriever.py        RAG 檢索
│  │  ├─ response_builder.py 結構化回覆 + 防幻覺護欄
│  │  ├─ data_store.py       載入並驗證 JSON 資料
│  │  └─ schemas.py          Pydantic 請求/回應模型
│  ├─ data/
│  │  ├─ buildings.json      建築物（座標、處室、時間、電話…）
│  │  ├─ knowledge.json      知識庫（內容、來源、步驟、確認日期）
│  │  └─ places.json         空間推薦屬性
│  ├─ tests/                 驗收情境與 Agent 迴圈測試
│  ├─ requirements.txt
│  └─ .env.example
├─ frontend/
│  ├─ src/
│  │  ├─ App.jsx             版面、狀態、地圖與對話連動
│  │  ├─ api.js              呼叫後端（前端沒有任何金鑰）
│  │  └─ components/         MapView / ChatPanel / AssistantMessage / BuildingCard / DataBadge
│  └─ package.json …
└─ .tools/node/              Node.js 免安裝版（本機開發用，不需提交）
```

## 4. 啟動方式（本機）

需求：Python 3.10+、Node.js 20+（本專案已在 `.tools/node` 放了 Node.js v26 LTS 免安裝版；你也可以自行安裝 Node.js LTS）。

**① 後端**

```powershell
cd backend
```

```powershell
python -m pip install -r requirements.txt
```

```powershell
Copy-Item .env.example .env
```

（要啟用 AI 時，在 `backend/.env` 填入 `OPENROUTER_API_KEY=sk-or-...`（或 Claude API 的 `ANTHROPIC_API_KEY`）；都不填就是「離線示範模式」，一樣能完整操作。修改 `.env` 後要重新啟動後端。）

**使用 OpenRouter**：`LLM_PROVIDER=auto` 偵測到 `OPENROUTER_API_KEY` 就會走 OpenRouter（OpenAI 相容的 function calling），預設模型 `anthropic/claude-haiku-5.5`（每百萬 token 輸入 $0.1／輸出 $0.5，每題約 4–5 秒；6 個驗收情境皆通過）。需要更強推理時可在 `.env` 改 `OPENROUTER_MODEL=anthropic/claude-sonnet-5.5`（$2／$10）或 `anthropic/claude-opus-5.5`（$4／$20）。啟動後右上角會顯示目前使用的模型。

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

**② 前端（開發模式，另開一個終端機，在專案根目錄）**

```powershell
$env:Path = "$PWD\.tools\node;$env:Path"; cd frontend; npm install; npm run dev
```

開啟 http://localhost:5173 。Vite 會把 `/api` 代理到 `http://127.0.0.1:8000`。

**③ 展示／正式模式（單一伺服器）**：先 `npm run build` 產生 `frontend/dist`，之後只要啟動後端，開 http://localhost:8000 即可（FastAPI 直接提供前端檔案）。

### 使用 Microsoft Foundry 上的 Claude（適合 Microsoft 競賽）

在 `backend/.env` 設定：

```
LLM_PROVIDER=foundry
ANTHROPIC_FOUNDRY_API_KEY=你的金鑰
ANTHROPIC_FOUNDRY_RESOURCE=你的 Foundry 資源名稱
```

## 5. 測試方法

```powershell
cd backend; python -m pytest -q
```

預設不呼叫 LLM、不花費用（16 項，含 OpenRouter 工具迴圈模擬測試；API、輸入驗證、檢索、5 個驗收情境、護欄、Claude 工具迴圈的模擬測試）。
填好金鑰後，可用真正的 Claude 再跑一次驗收情境（會產生 API 費用）：

```powershell
cd backend; $env:RUN_LLM_TESTS='1'; python -m pytest -q
```

### 驗收情境（企劃書 柒、二）

| # | 輸入 | 驗收標準 |
|---|---|---|
| 1 | 我的學生證不見了，該怎麼辦？ | 辨識為學生證補辦；顯示負責單位、步驟卡、來源；地圖定位行政大樓；顯示「示範資料」警示 |
| 2 | 總圖書館在哪裡？ | 地圖飛到總圖書館並開啟資訊卡（含導航按鈕） |
| 3 | 我要申請自行車證。 | intent = 任務導引，≥3 張步驟卡＋官方網站連結 |
| 4 | 我想找讀書的地方。→ 希望安靜一點。 | 第二句保留「讀書」用途並加上「安靜」，只推薦符合條件的地點 |
| 5 | 宿舍網路要怎麼申請？（未收錄） | 顯示「資料不足」，不產生步驟或來源，提供官方網站 |

以上 5 項已在離線示範模式下通過自動測試與瀏覽器實測（桌機與手機寬度）。**Claude 模式目前只以模擬回應測過工具迴圈，尚未用真實 API Key 跑過**，請填入金鑰後執行 `RUN_LLM_TESTS=1` 驗證。

## 6-0. 一鍵啟動與暫時公開（本機）

- **只在本機用**：雙擊 `啟動網站.bat`，開 http://localhost:8000 。
- **公開到網路**：雙擊 `公開網站.bat`。會啟動網站並用 Cloudflare 快速通道（`.tools/cloudflared.exe`，官方 2026.10.7 版，已驗 SHA256）產生 `https://xxxx.trycloudflare.com` 網址，自動複製到剪貼簿並存到 `目前公開網址.txt`。
  - 只在這台電腦開著、黑色視窗沒關時能連；關掉視窗即停止公開。每次重新公開網址都會改變。
  - 防止 AI 費用暴增：每位訪客 10 分鐘最多 15 題、全站每天最多 600 題（可在 `backend/.env` 設 `RATE_LIMIT_PER_IP`、`RATE_LIMIT_WINDOW_SECONDS`、`RATE_LIMIT_DAILY`）。
  - 記錄檔在 `.tools/logs/`。

## 6-1. 部署到 Render（固定網址）

**目前網址：https://ncu-campus-ai.onrender.com**（GitHub：Bcheng912/ai-NCU_campus，推送到 main 即自動重新部署）

已備好 `Dockerfile`（先建置前端，再用 FastAPI 提供網頁與 API）與 `render.yaml`（Render Blueprint）。

1. 雙擊執行 `.tools\make_upload.ps1`（右鍵 → 用 PowerShell 執行），產生 `上傳到GitHub\` 資料夾。腳本會檢查裡面沒有 `.env` 和 API Key。
2. GitHub 建立新的 **Private** repo → 「uploading an existing file」→ 把 `上傳到GitHub\` **裡面的所有檔案和資料夾**拖進去（不是拖資料夾本身）→ Commit。
3. Render（https://render.com）用 GitHub 登入 → **New → Blueprint** → 選這個 repo → 提示輸入 `OPENROUTER_API_KEY` 時貼上金鑰 → Apply。
4. 約 5 分鐘建置完成，網址為 `https://ncu-campus-ai.onrender.com`（名稱被用走時 Render 會加後綴）。
5. 之後更新：重跑步驟 1，把變更的檔案再上傳到 GitHub，Render 會自動重新部署。

注意：免費方案 15 分鐘沒人使用會休眠，下一位訪客要等約 1 分鐘喚醒；Demo 前先自己開一次。提問次數限制存在記憶體，重新部署或休眠後會歸零。

## 6. 其他正式部署方式

本專案是「單一 FastAPI 服務 + 靜態前端」，部署只需一個 Python Web 服務：

1. `cd frontend && npm run build`（產生 `frontend/dist`）
2. 把整個專案（含 `frontend/dist`，不含 `.env`、`node_modules`、`.tools`）部署到 **Azure App Service（Python）** 或 Render / Railway。
3. 啟動指令：`python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`
4. 在平台的「環境變數」設定 `ANTHROPIC_API_KEY`（或 Foundry 三個變數）與 `CORS_ORIGINS`，**不要**把 `.env` 上傳。

## 7. 資料查證狀態（2026-11-28 更新）

| 資料 | 狀態 | 官方來源 |
|---|---|---|
| 學生證遺失補發（流程、費用、聯絡分機） | ✅ 已查證 | [教務處《學生證使用說明》115.04.15 修正](https://pdc.adm.ncu.edu.tw/static/file/19/1019/img/233/531580458.pdf) |
| 註冊組位置：教研大樓 3 樓 | 部分查證（111 年搬遷公告） | [中大新聞：教務處喬遷教研大樓](https://www.ncu.edu.tw/tw/news/show.php?num=2209) |
| 自行車證資格、效期、補發、罰則 | ✅ 已查證 | [《自行車管理細則》110.05.05 修正](https://www.oga.ncu.edu.tw/resource/attachment/2117229496.pdf) |
| 自行車證申請路徑、領證方式 | 部分查證（112 學年系所轉知公告） | 事務組辦公室位置**未查證** |
| 總圖書館本學期開放時間、電話 | ✅ 已查證 | [圖書館〈學期中開放時間〉](https://www.lib.ncu.edu.tw/open/hours_se.php) |
| 22 棟上課大樓的名稱、代碼、英文名、學院辦公室 | ✅ 已查證（建築標為部分查證，因座標來自 OSM） | [《上課大樓名稱代號對照表》](https://course.ncu.edu.tw/static/file/14/1014/img/371/building.pdf) |
| 依仁堂、中大國民運動中心的設施 | 部分查證（開放時間未查證） | [體育室《運動場地借用及管理細則》](https://www.oga.ncu.edu.tw/resource/attachment/1142548532.pdf) |
| 國鼎圖書資料館（國鼎分館）開放時間 | ✅ 已查證 | [圖書館〈學期中開放時間〉](https://www.lib.ncu.edu.tw/open/hours_se.php) |
| 學務處各單位位置與分機（處本部、職涯中心、生輔組／校安、課外組、衛保組、諮商中心，皆在中正圖書館） | ✅ 已查證 | [學務處](https://osa.ncu.edu.tw/about)、[諮商中心](https://love.adm.ncu.edu.tw/NCU_counsel/)、[生輔組](https://military.ncu.edu.tw/location.php)、[衛保組](https://health.ncu.edu.tw/zh)、[職涯中心](https://careercenter.ncu.edu.tw/) |
| 中正圖書館（第二行政中心）座標 | ✅ 已查證 | 學務處官網內嵌地圖 |
| 住宿服務組（國際學舍 1 樓）與宿舍 24 小時專線 | ✅ 已查證（國際學舍座標取自 OSM） | [住宿組〈關於我們〉](https://shsd.ncu.edu.tw/Home/About) |
| 自行車證申請與領證（Portal 申請 → 事務組電子簽收領證，分機 57309）、停用通報 | ✅ 已查證 | [事務組操作手冊（2025-12-18）](https://www.oga.ncu.edu.tw/resource/attachment/40033481.pdf) |
| 事務組業務與分機、機車入校規範、停車收費標準與通行證、器材借用、垃圾分類與垃圾車時間 | ✅ 已查證 | [事務組](https://www.oga.ncu.edu.tw/34fba40c)：[機車規範](https://www.oga.ncu.edu.tw/resource/attachment/472862467.pdf)、[停車收費標準](https://www.oga.ncu.edu.tw/resource/attachment/1305683686.pdf)、[物品借用要點](https://www.oga.ncu.edu.tw/resource/attachment/864791197.pdf)、[垃圾車時間表](https://www.oga.ncu.edu.tw/resource/attachment/1138624971.pdf) |
| 對外交通（132/133/133A、172/173、9025A、臺聯大專車、中研院區間車） | ✅ 已查證（115.02.26 版） | [對外交通資訊](https://www.oga.ncu.edu.tw/resource/attachment/770951872.pdf) |
| 志道樓＝學生活動中心 | ✅ 已查證 | 事務組校內垃圾車路線圖 |
| 舊：自行車證申請路徑、事務組電話 57315 | ✅ 已查證 | [事務組〈自行車證申請路徑〉](https://www.oga.ncu.edu.tw/34fba40c/news/cf63c09c/detail/b8469e66-c7d8-4e93-99be-0039ab4f8b2b) |
| 事務組、出納組在行政大樓 1 樓 | ✅ 已查證（課外組官方 FAQ） | [課外組常見問題](https://club.adm.ncu.edu.tw/qa) |
| 電算中心 Service Desk（志希館 1F）與服務時間 | ✅ 已查證；宿網申請步驟未查證 | [電算中心〈服務時間〉](https://www.cc.ncu.edu.tw/p/412-1033-146.php) |
| 國際事務處（教研大樓 1F） | 部分查證（官網 TLS 憑證異常，只能依搜尋摘要） | — |
| 校園餐廳（松苑、九舍餐廳整修中；松果餐廳、十四舍商場、小木屋鬆餅、路易莎咖啡營業時間） | ✅ 已查證 | [校網〈餐廳與商店〉](https://www.ncu.edu.tw/p/412-1000-116.php?Lang=zh-tw) |
| 松果餐廳、十四舍商場的個別店家與營業時間 | ✅ 已查證 | 校網所連結的[資產組〈校園餐廳介紹〉](https://www.oga.ncu.edu.tw/2e319283/news/daeb8e93)（2025-12-01 公告，依分類篩選確認店家所在位置） |
| 統一超商（4 處）、校外 24 小時超商、郵局、第一銀行、ATM | ✅ 已查證 | 校網〈餐廳與商店〉 |
| 書局、Apple 授權店、眼鏡、髮廊、洗衣、影印、生活百貨 | ✅ 已查證 | 同上 |
| 運動場館開放時間（羽球館、依仁堂、網球場、游泳池、重訓室、桌球、SPA）與電話 | ✅ 已查證 | [體育室〈開放時間〉](https://pe.ncu.edu.tw/about/29.html)、[〈場館介紹〉](https://pe.ncu.edu.tw/about/63.html) |
| 社團活動場地（游藝館、志道樓、據德樓）、場地管理員 209 室 | ✅ 已查證 | [課外組](https://club.adm.ncu.edu.tw/qa) |
| E3 環工化工館、S 科學一館的座標 | 部分查證（推定對應 OSM「環工所」「地球科學院」） | — |
| 雙主修、輔系／輔學程、學分學程辦法（含申請時程、學分、證書、延畢規定、任務步驟） | ✅ 已查證 | [115 教務章則彙編](https://pdc.adm.ncu.edu.tw/p/412-1019-2330.php?Lang=zh-tw)：[雙主修辦法](https://pdc.adm.ncu.edu.tw/static/file/19/1019/img/418/435451113.pdf)、[輔系輔學程辦法](https://pdc.adm.ncu.edu.tw/static/file/19/1019/img/418/423700640.pdf)、[學分學程辦法](https://pdc.adm.ncu.edu.tw/static/file/19/1019/img/418/850891200.pdf) |
| 115 學年度學分學程清單、申請流程與 Q&A | ✅ 已查證 | [課務組〈學分學程〉](https://course.ncu.edu.tw/p/412-1014-84.php?Lang=zh-tw) |
| 微學程申請方式、Q&A、18 個微學程清單 | ✅ 已查證 | [課務組〈微學程〉](https://course.ncu.edu.tw/p/412-1014-756.php?Lang=zh-tw) |
| 17 棟宿舍（分區、男女宿、性別友善）、會客場所、四區傳達室 | ✅ 已查證（宿舍座標取自 OSM） | [住宿組〈宿舍介紹〉〈關於我們〉〈會客規定〉](https://shsd.ncu.edu.tw/Dormitory) |
| 宿舍收費（114 學年） | ✅ 已查證（115 學年依最新公告） | [學生宿舍收費一覽表](https://in.ncu.edu.tw/~ncu7221/OSDS/table/%E5%AD%B8%E7%94%9F%E5%AE%BF%E8%88%8D%E6%94%B6%E8%B2%BB%E4%B8%80%E8%A6%BD%E8%A1%A8NCU%20Dormitory%20Rating%20List%20(%E6%9B%B4%E6%96%B0%E8%87%B3114%E5%AD%B8%E5%B9%B4).pdf) |
| 宿舍申請、退宿退費、生活規定、郵件、修繕、緊急聯絡、病痛就醫 | ✅ 已查證 | [住宿組〈宿舍Q&A〉](https://shsd.ncu.edu.tw/Home/QA)、[〈學生安全〉](https://shsd.ncu.edu.tw/Info/Emergency) |
| 女14舍整修（115/11–116/8 全棟淨空）、東區傳達室暫遷男11舍 1 樓 | ✅ 已查證 | [住宿組公告](https://shsd.ncu.edu.tw/News/Detail/8143) |

> 注意：總務處舊的〈校園福利廠商〉網站（ncu.edu.tw/oga-affair/ncustore）內容已過時（仍列全家便利商店與松苑、九舍舊店家），請勿再作為來源；餐廳商店一律以校網〈餐廳與商店〉為準。

### 2026-11-28 實地確認（查證清單逐項勾選）

用[查證清單](https://claude.ai/artifact/J2dRq3Ws57RxK5bUnKfUAa)逐項確認後，所有建築、知識庫文章與推薦地點都改為「已查證」：

- **地圖位置**：56 棟建築的 OSM 座標都實地確認正確（含 E1 工程二館、E3 環工化工館、S 科學一館）；移除「中央大學後門」標記。
- **資料衝突的結論**：女14舍整修期間，郵局與 B1 十四舍商場照常營業；器材借用 09:00 開始受理；資電學院院辦在工程五館。
- **其他修正**：中大湖已無行動購物車；取消「教學研究綜合大樓公共區域」推薦地點；K書中心、總圖閱覽區、總圖討論空間的屬性（安靜、插座、可否討論與飲食）改為實地確認值。
- 大樓「內部配置」等本平台沒有收錄的資料，回答時會說「未收錄」，不是「未查證」。

地圖共 91 個地點（含地標、公車站、停車場、YouBike 與 OLOO 站點）；可用分類篩選，也可以輸入教室編號（例如 `S4-625`、`LS-201`）定位大樓。E4 機電實驗室不標示；R3 研究中心大樓二期在校園西側前瞻科技研究中心旁（總務處校園建物圖），OSM 沒有可對應的座標，地圖未標示。

介面標籤：**已查證**（綠）／**部分查證**（藍）／**示範資料**（黃）。

### 仍需補的資料

1. 行政大樓平面圖（各樓層處室）：尚未找到可引用的官方頁面。
2. 寒假（12/27 起）圖書館開放時間公布後更新 `knowledge.json`。

## 7-1. 原始的資料待辦

1. 逐筆到中央大學官方網站核對 `knowledge.json`：負責單位、所需文件、費用、步驟、正確的官方頁面網址。
2. 核對後把 `data_status` 改為 `"verified"`、`last_verified` 填日期（例如 `"2026-11-25"`）——介面標籤會自動從「示範資料」變成「已驗證」。
3. `buildings.json` 補上處室樓層、服務時間、電話與照片；實地確認座標。
4. `places.json` 實地確認安靜程度、插座、是否可討論。
5. 建議擴充到 20 題測試集，用於企劃書「問題回答正確率」指標。

## 8. Demo 建議流程（約 3 分鐘）

1. 說明問題：資訊分散在多個網站 →
2. 輸入「我的學生證不見了，該怎麼辦？」→ 展開「AI Agent 執行過程」說明工具呼叫 →
3. 「我要申請自行車證」→ 步驟卡＋地圖定位 →
4. 「我想找讀書的地方」→「希望安靜一點」→ 展示對話記憶 →
5. 「宿舍網路要怎麼申請？」→ 展示不亂編、誠實回報資料不足。

## 9. 更新紀錄

**2026-11-23～27｜初版**
- 建立平台：FastAPI 後端、React＋Leaflet 互動地圖；AI Agent 用工具查校園知識庫，回傳結構化 JSON，不編造資料、示範資料會標示。
- 依官方資料建立知識庫：學務處、教務處、總務處、圖書館、宿舍、餐廳商店、雙主修／輔系／學程、交通與停車等。
- AI 改用 OpenRouter 上較便宜的模型；網站不顯示 AI 型號與舊名稱。
- 加上每人與全站每日提問上限，並可用 Cloudflare 暫時公開。

**2026-11-28**
- 部署到 Render 固定網址，程式碼上傳 GitHub。
- 新增工程二館。
- 逐項實地查證 100 筆資料：全部改為已查證；修正女14舍郵局照常營業、器材借用 09:00、資電學院院辦在工程五館；移除後門標記與教研大樓公共區域。
- 行政大樓加上 1 樓平面圖與總務處各組位置。
- 66 個系所、學程與學院加上官網連結與所在大樓。
- 國民運動中心加上線上預約網站與預約規定。
- 處室資訊卡加上官網連結；補上秘書室、環安中心等行政單位位置。
- 移除網站與文件中的「MVP」字樣。
- 每棟建築可開 Google 街景；21 棟建築加上 Wikimedia Commons 實景照片（附作者與授權）。
- 新增地標（校門、大操場、聽松台等）、5 個校內公車站與 7 個停車場；依總務處校園建物圖修正研究中心大樓二期位置。
- 地圖限制在中央大學校園範圍內，校外區域變灰並畫出校界。
- 新增校內 3 個 YouBike 站（官方座標）與 13 個 OLOO 滑板車站（依官方校園導覽圖約略標示）。
- 再補 5 張自由授權照片（校門、機械館、百花川、復校紀念碑、YouBike 圖書館站），有照片的地點增為 26 個。
- 地圖新增「找」快速按鈕（便利商店、ATM／郵局、吃飯、影印、自習、保健／諮商、書局／生活用品），一鍵標出校內所有相關地點；補上行政大樓第一銀行與聽松台 ATM。
- 知識庫新增 8 篇（共 55 篇）：選課、115 學年度校曆、學雜費／減免／就學貸款、休學復學退學、畢業離校、成績單與在學證明、轉系、緊急聯絡電話與失物招領；衛保組服務時間依官網更正。
