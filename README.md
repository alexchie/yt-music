# YT Music 每日自動影片

每天自動做三支約 1 小時的 lofi 音樂影片（08:00、14:00、20:00 發布），每支都上傳英文版和日文版各一次，
所以 YouTube 每天會多六支影片。每支影片從 Google Drive 音樂庫隨機挑 8–9 首、以隨機順序排列，接點都用淡出淡入銜接，
背景是當天從網路抓的一張免版權相關照片（照片來源寫在 YouTube 說明裡，不放在畫面上），配上曲名字幕，
第 0 秒放封面，套用主題庫裡當天的英文主題、標題、說明與標籤，上傳到 Google Drive，
接著自動上傳到 YouTube，早上 8 點寄出通知信。整個流程不需要呼叫 AI，也沒有 API 費用。

| 時間（台灣） | 流程 | 檔案 |
|---|---|---|
| 01:17（03:47、06:17、09:47、13:47 補跑） | 製作當天三支影片並上傳 Google Drive；已做好的會跳過，GitHub 排程延遲或漏跑時由後面的時間補上 | `.github/workflows/daily-video.yml` |
| 影片做好後 | 英日兩版都上傳到 YouTube，排程在 08:00 / 14:00 / 20:00 公開（07:10、11:10、16:20、20:10 再檢查一次） | `.github/workflows/daily-upload.yml` |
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
每支影片上傳後會自動加進兩個播放清單（英文版進英文清單、日文版進日文清單）：
- **情境**（一定有一個）：雨天、深夜、讀書專注、早晨咖啡、居家放鬆（都對不上時用居家放鬆）
- **季節**（主題有提到才加）：聖誕、冬天、秋天

依主題英文的標題、封面字和標籤比對 `data/playlists.json` 裡的關鍵字來分類。播放清單第一次用到時自動建立（公開），
ID 記在 `data/playlist_ids.json`；頻道上已經有同名清單的話會直接沿用。想改清單名稱、說明或關鍵字，編輯
`data/playlists.json` 即可（已建立的清單改名要到 YouTube Studio 改，或刪掉 `playlist_ids.json` 裡那一行讓它重建）。
以前上傳的影片每次執行會補加 6 支，大約兩週內全部補完。

## 主題庫
- **早上的影片**用 `data/themes.json`：每天一個主題，依日期排好，目前排到 **2027-01-18**。
- **晚上的影片**用 `data/themes_pool.json`：不分日期，依順序取下一個沒用過的主題（目前 60 個）。
- 每個主題的英文欄位在最外層，日文版放在 `ja` 裡（`cover_title`、`cover_subtitle`、`youtube_title`、`description`、`hashtags`、`tags`；舊的中文版在 `zh`，目前沒用到）。新增主題時記得也寫 `ja`，沒有 `ja` 的主題只會上傳英文版。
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
每支影片依序從 [Unsplash](https://unsplash.com/)、[Pexels](https://www.pexels.com/)、[Pixabay](https://pixabay.com/)、[Wikimedia Commons](https://commons.wikimedia.org/)、[Openverse](https://openverse.org/) 搜尋一張可免費商用的寬幅照片，用過的照片不會再用。
- Unsplash、Pexels、Pixabay 需要免費 API key，放在 GitHub Secrets 的 `UNSPLASH_ACCESS_KEY`、`PEXELS_API_KEY`、`PIXABAY_API_KEY`（沒放就跳過）。
  Unsplash：註冊後到 https://unsplash.com/oauth/applications/new 建立應用，複製 Access Key；
  Pexels（2026-12 暫停發新 key）：註冊後到 https://www.pexels.com/api/new/ 申請；Pixabay：登入後在 https://pixabay.com/api/docs/ 的「Parameters」看到 key。
  Pixabay 一般的 key 只給 1280 px 的圖，比影片畫面（1920 px）小，所以只有申請到 Pixabay 完整 API 權限後才會用到。
- Wikimedia Commons、Openverse 不需要 key，只用 CC0 或公有領域的照片，但風景咖啡廳的照片很少。

底圖只用**看得到風景的咖啡廳**（海邊、湖邊、山上、河邊…），定義在 `scripts/scenes.py` 的 `cafe_view`：
只用「seaside cafe」「lakeside cafe」「cafe with a view」這類關鍵字搜尋，照片檔名要**同時**提到咖啡廳（cafe、coffee…）
和風景（sea、lake、mountain、view…）才會採用；檔名像信件、地圖、畫作、太空或軍事照片的一律跳過。
畫質：原圖寬度至少 2400 px，以 2560 px 下載後縮成 1920×1080，比直接用 1920 px 的圖清楚。
想恢復其他場景（街景、唱片…），把場景名稱加進 `ALLOWED_SCENES` 即可。

照片出處會加在 YouTube 說明的曲目表後面，例如：
`Background photo: "Seaside cafe" by Jane (CC0 1.0) via Wikimedia Commons: https://...`

兩邊都找不到合適的照片或連不上時，重新下載一張以前用過的風景咖啡廳照片；連這也沒有時才用 `assets/backgrounds/` 裡的客廳圖。
想放自己的照片，可以換掉 `assets/backgrounds/` 裡的圖（建議 16:9、至少 1920×1080）。

## 封面
- **英文封面**：Cormorant Garamond 襯線字，大標＋小字。
- **日文封面**：[しっぽり明朝 Shippori Mincho](https://github.com/fontdasu/ShipporiMincho)（OFL 開源授權，可免費商用），
  和英文同樣是優雅的襯線（明朝）風格、同樣的版面：大標＋細線＋小字。字型設定在 `scripts/make_video.py` 的 `JA_COVER_FONTS`。
- 影片開頭 6 秒的封面畫面一律用英文封面；日文版上傳時用日文封面當縮圖。
- 中文版（含中文封面 A/B 測試）已停用；把 `config.json` 的 `languages` 加回 `"zh"` 就會恢復。

## 每天的產出
`YT Music Output` 裡每支影片會有這些檔案（只保留最近 3 天，更舊的會自動永久刪除）：
- `日期_時段_主題.mp4`：影片
- `日期_時段_主題_en_cover.jpg` / `_ja_cover.jpg`：英文與日文封面（YouTube 縮圖）
- `日期_時段_主題_en_description.txt` / `_ja_description.txt`：標題、說明（含曲目時間軸）、標籤與發布時間

每天的結果記在 `data/history.json`。這個檔每天自動 commit，
也讓公開 repo 保持活動，排程不會因 60 天無活動被 GitHub 停用。
