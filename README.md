# YT Music 每日自動影片

每天自動做三支約 1 小時的 lofi 音樂影片（08:00、14:00、20:00 發布），每支都上傳中文版和英文版各一次，
所以 YouTube 每天會多四支影片。每支影片從 Google Drive 音樂庫隨機挑 8–9 首、以隨機順序排列，接點都用淡出淡入銜接，
背景是當天從網路抓的一張免版權相關照片（照片來源寫在 YouTube 說明裡，不放在畫面上），配上曲名字幕，
第 0 秒放封面，套用主題庫裡當天的英文主題、標題、說明與標籤，上傳到 Google Drive，
接著自動上傳到 YouTube，早上 8 點寄出通知信。整個流程不需要呼叫 AI，也沒有 API 費用。

| 時間（台灣） | 流程 | 檔案 |
|---|---|---|
| 01:17（03:47、06:17、09:47、13:47 補跑） | 製作當天三支影片並上傳 Google Drive；已做好的會跳過，GitHub 排程延遲或漏跑時由後面的時間補上 | `.github/workflows/daily-video.yml` |
| 影片做好後 | 中英兩版都上傳到 YouTube，排程在 08:00 / 14:00 / 20:00 公開（07:10、11:10、16:20、20:10 再檢查一次） | `.github/workflows/daily-upload.yml` |
| 07:52 | 寄出 YouTube 標題、說明、標籤 | `.github/workflows/daily-email.yml` |

GitHub 排程常會晚幾分鐘到十幾分鐘才啟動，所以信件排在 07:52。

## 一次性設定

### 1. Google Drive
建立兩個資料夾（放在「我的雲端硬碟」最上層）：
- `YT Music Library`：放音樂檔（mp3 / m4a / wav / flac 都可以），檔名就是畫面上顯示的曲名
- `YT Music Output`：成品會放在這裡

### 2. rclone（讓 GitHub 能存取你的 Google Drive）
在自己的電腦執行：
```
winget install Rclone.Rclone
rclone config
```
依序選：`n`（新增）→ 名稱輸入 `gdrive` → 類型選 `drive` → client_id / secret 直接 Enter →
scope 選 `1`（完整存取）→ 其他一路 Enter → `Use web browser` 選 `y`，在瀏覽器登入 Google 並允許。
完成後執行 `rclone config file` 找到設定檔，把整個檔案內容複製起來（下一步用）。

### 3. Gmail 應用程式密碼
Google 帳戶需先開啟兩步驟驗證，再到 https://myaccount.google.com/apppasswords 建立一組 16 碼密碼。

### 4. GitHub Secrets
repo → Settings → Secrets and variables → Actions → New repository secret：

| 名稱 | 內容 |
|---|---|
| `RCLONE_CONF` | 第 2 步複製的 rclone 設定檔全文 |
| `GMAIL_ADDRESS` | 寄信用的 Gmail 地址 |
| `GMAIL_APP_PASSWORD` | 第 3 步的 16 碼密碼 |
| `MAIL_TO` | （選填）收信地址，不填就寄給自己 |

資料夾名稱不同的話，可在同一頁的 Variables 新增 `DRIVE_LIBRARY_FOLDER` / `DRIVE_OUTPUT_FOLDER`。

### 5. YouTube 自動上傳
影片在 Drive（rclone 登入的那個 Google 帳號）裡，上傳到另一個帳號的 YouTube 頻道也沒問題，
因為兩邊各用各的授權。

1. 用**要上傳的 YouTube 帳號**登入 https://console.cloud.google.com/ ，建立新專案。
2. 「API 和服務 → 程式庫」搜尋 **YouTube Data API v3** → 啟用。
3. 「OAuth 同意畫面」：使用者類型選「外部」，填應用程式名稱與 email；完成後按「**發布應用程式**」改成正式版
   （維持「測試中」的話，授權每 7 天就會失效）。
4. 「憑證 → 建立憑證 → OAuth 用戶端 ID」，類型選「**電腦版應用程式**」，下載 JSON 存成 `client_secret.json`。
5. 在自己的電腦執行：
   ```
   pip install google-auth-oauthlib
   python scripts/get_youtube_token.py
   ```
   瀏覽器會跳出登入畫面：選 YouTube 頻道所在的帳號（看到「Google 尚未驗證這個應用程式」就按「進階 → 前往」）。
   先貼上 OAuth 用戶端 ID 和密碼（或在指令後面加上 `client_secret.json` 的路徑），登入後終端機會印出三個值。
6. 在 GitHub Secrets 新增 `YT_CLIENT_ID`、`YT_CLIENT_SECRET`、`YT_REFRESH_TOKEN`。
7. （選填）在 Variables 新增 `YT_PRIVACY`：`public`（預設）、`unlisted` 或 `private`。

注意：
- **Google 未審核的專案，上傳的影片一律會被鎖成「私人」**，即使設定 public。要自動公開，需提交
  [YouTube API 稽核申請](https://support.google.com/youtube/contact/yt_api_form)；通過前請到 YouTube Studio 手動改公開或排程。
- 自訂縮圖需要頻道完成手機驗證（https://www.youtube.com/verify）；沒驗證的話影片照常上傳，只是不會設縮圖。
- 每天的上傳紀錄（影片網址）記在 `data/uploads.json`，同一支影片不會重複上傳。
- 加入播放清單需要比上傳更大的權限（`youtube`）。2026-11 以前拿的 refresh token 只有上傳權限：
  影片照常上傳，只是不會進播放清單（Actions 會顯示警告）。重跑一次第 5 步的 `get_youtube_token.py`，
  把新的 `YT_REFRESH_TOKEN` 更新到 GitHub Secrets 即可，`YT_CLIENT_ID` / `YT_CLIENT_SECRET` 不用改。
- API 每日免費配額 10,000 單位，每次上傳 1,600 單位，一天 3 支 × 2 種語言 = 6 支（含縮圖 9,900 單位）剛好用滿。加入播放清單排在上傳之後，用剩下的額度，所以播放清單可能晚幾天才補齊。額度用完時上傳會停下，剩下的在太平洋時間午夜（台灣 16:00，夏令 15:00）額度重置後由下一次執行補傳。
- 影片會在 08:00 / 14:00 / 20:00（台灣時間）自動公開；如果上傳時已經過了發布時間，就直接公開。

### 6. 測試
repo → Actions → Daily video → Run workflow，成功後 Daily YouTube upload 會自動接著跑，再跑一次 Daily email。

## 播放清單
每支影片上傳後會自動加進兩個播放清單（中文版進中文清單、英文版進英文清單）：
- **情境**（一定有一個）：雨天、深夜、讀書專注、早晨咖啡、居家放鬆（都對不上時用居家放鬆）
- **季節**（主題有提到才加）：聖誕、冬天、秋天

依主題英文的標題、封面字和標籤比對 `data/playlists.json` 裡的關鍵字來分類。播放清單第一次用到時自動建立（公開），
ID 記在 `data/playlist_ids.json`；頻道上已經有同名清單的話會直接沿用。想改清單名稱、說明或關鍵字，編輯
`data/playlists.json` 即可（已建立的清單改名要到 YouTube Studio 改，或刪掉 `playlist_ids.json` 裡那一行讓它重建）。
以前上傳的影片每次執行會補加 6 支，大約兩週內全部補完。

## 主題庫
- **早上的影片**用 `data/themes.json`：每天一個主題，依日期排好，目前排到 **2027-01-18**。
- **晚上的影片**用 `data/themes_pool.json`：不分日期，依順序取下一個沒用過的主題（目前 60 個）。
- 每個主題的英文欄位在最外層，中文版放在 `zh` 裡（`cover_title`、`cover_subtitle`、`youtube_title`、`description`、`hashtags`、`tags`）。
  兩版用同一支影片、同樣的音樂和畫面（影片開頭是英文封面），縮圖則各用自己語言的封面。
- 任一個主題庫只剩 14 天以內時，通知信會提醒你補充。

每個主題包含：

| 欄位 | 說明 |
|---|---|
| `date` | 使用日期（台灣時間） |
| `background` | 當天的背景圖檔名（`assets/backgrounds/` 裡） |
| `cover_title` / `cover_subtitle` | 封面上的大標與小字 |
| `youtube_title` | YouTube 標題。英文標題請把搜尋關鍵字放最前面（例如 `christmas lofi ✨ ...`、`rainy city lofi 🌧 ...`），情境描述放後面 |
| `description` | 說明文前兩段；程式會再接上一句訂閱邀請、曲目時間軸和 hashtag |
| `hashtags` / `tags` | 程式會在 `tags` 後面自動補上 lofi 通用標籤 |
| `theme_note_zh` | 給你看的中文主題說明，寫在通知信裡 |
| `image_query` | （選填）背景照片的英文搜尋關鍵字，例如 `rainy window cozy room`；沒填就用封面標題 |

想改哪一天的標題，直接編輯該筆再 push 即可。主題庫只剩 14 天以內時，通知信會提醒你補充；
若某天沒有排主題，影片照常產出，但會用通用的備用標題，信裡也會註明。

## 可調整的設定（`config.json`）

| 欄位 | 說明 |
|---|---|
| `track_count_min` / `track_count_max` | 每支影片的歌曲數（每天在這個範圍內隨機；兩者相同就是固定首數，目前 15 首） |
| `crossfade_seconds` | 歌曲間淡入淡出秒數 |
| `cover_seconds` | 開頭封面顯示秒數 |

## 背景圖
每天先從 [Wikimedia Commons](https://commons.wikimedia.org/)、再從 [Openverse](https://openverse.org/) 搜尋一張**CC0 或公有領域**（不需標示也可商用）的寬幅照片，用過的照片不會再用。

底圖只能是這 8 種場景：**咖啡廳、景點、街景、風景、城市景點、唱片、音響、讀書**（定義在 `scripts/scenes.py`）。
程式依主題的英文標題和標籤挑最接近的場景（例如 coffee → 咖啡廳、record → 唱片），對不上就依日期輪流；
只用該場景的關鍵字搜尋（主題裡的雨、雪、夜晚等字會加在前面），而且照片檔名要提到該場景（例如 cafe、street、vinyl），
檔名像信件、地圖、畫作、太空或軍事照片的一律跳過。
照片出處會加在 YouTube 說明的曲目表後面，例如：
`Background photo: "Rainy window" by Jane (CC0 1.0) via Wikimedia Commons: https://...`

兩邊都找不到合適的照片或連不上時，改用 `assets/backgrounds/` 裡的圖（由主題庫的 `background` 決定，都是唱片機和音響的客廳）。

## 封面
- **英文封面**：Cormorant Garamond 襯線字，大標＋小字，維持原樣。
- **中文封面**：[霞鶩文楷 LXGW WenKai TC](https://github.com/lxgw/LxgwWenkaiTC)（OFL 開源授權，可免費商用）粗體大標，
  下面一個醒目的關鍵詞標籤（例如「聖誕 lofi」「雨天 lofi」「咖啡廳 lofi」）加上「讀書・工作・放鬆」。
  關鍵詞依主題自動挑選，規則在 `scripts/scenes.py` 的 `cover_keywords_zh`。想換字型，把字型檔放進 `assets/fonts/`，
  改 `scripts/make_video.py` 的 `ZH_COVER_FONT` 即可。
- **中文封面 A/B 測試**：中文封面有兩種版本輪流出現，早上和晚上的影片每天互換，兩天內兩個時段都會輪到兩種：
  - 關鍵詞版：大標＋「聖誕 lofi」標籤＋「讀書・工作・放鬆」
  - 句子版：小標題＋一句完整的話當大字，例如「聽了真的會放鬆的音樂」（句子清單在 `scripts/scenes.py` 的 `SENTENCES_ZH`）

  每支影片用了哪一版記在 `data/history.json` 的 `zh_cover_variant` / `zh_cover_sentence`，每天的通知信裡也會寫。
  比較方式：YouTube Studio → 數據分析 → 觸及率 → 「曝光點閱率」，把中文版影片依版本分兩組比較平均點閱率；
  建議累積兩到三週（每組 10 支以上）再下結論。
建議 16:9、至少 1600×900；比例不同會自動從中間裁切。

## 每天的產出
`YT Music Output` 裡每支影片會有這些檔案（只保留最近 3 天，更舊的會自動永久刪除）：
- `日期_時段_主題.mp4`：影片
- `日期_時段_主題_zh_cover.jpg` / `_en_cover.jpg`：中文與英文封面（YouTube 縮圖）
- `日期_時段_主題_zh_description.txt` / `_en_description.txt`：標題、說明（含曲目時間軸）、標籤與發布時間

每天的結果記在 `data/history.json`。這個檔每天自動 commit，
也讓公開 repo 保持活動，排程不會因 60 天無活動被 GitHub 停用。
