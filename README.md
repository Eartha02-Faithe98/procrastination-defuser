# 💣 拖延症拆彈器 Procrastination Defuser

輸入一件一直拖著沒做的事，AI 把它包裝成一顆定時炸彈，拆成幾根荒謬又超小的「引線」。每一步都在 2 分鐘內做得完，配上倒數計時，一根一根剪斷就好。

OPEN LAB AI Build Challenge 2026 參賽作品。

## 功能

- **製造炸彈**：AI 產生炸彈名稱、危險等級，以及 5–7 個荒謬但真的有進度的步驟
- **荒謬程度**：可選「正常一點／荒謬／完全瘋掉」
- **剪線式拆彈**：一次只顯示一步，紅色 LED 倒數，按「✂️ 剪斷這條線」進到下一步，每剪一根會跳出一句吐槽
- **😵 我卡住了**：把目前這一步再拆成 2–3 個更小的步驟
- **時間到不懲罰**：只會噴彩帶，可以再給自己 2 分鐘
- **拆彈專家證書**：全部拆完後頒發 AI 取的封號，可以截圖分享
- **音效**：倒數滴答聲、剪線聲、彩帶聲（瀏覽器內建產生，可靜音）

## 架構

| 檔案 | 說明 |
| --- | --- |
| `web/index.html` | 前端網頁（單一檔案） |
| `prompt.txt` | 系統提示詞 |
| `worker/worker.template.js` | Cloudflare Worker 後端範本，呼叫 Claude API（結構化 JSON 輸出） |
| `build.py` | 把網頁與提示詞內嵌進 Worker，產生 `dist/worker.js` |
| `dev_server.py` | 本機測試伺服器（只用 Python 標準函式庫，行為與 Worker 相同） |

## 本機執行

```bash
cp .env.example .env      # 填入你自己的 ANTHROPIC_API_KEY
python dev_server.py      # 打開 http://localhost:8788
```

網址加上 `?demo`（例如 `http://localhost:8788/?demo`）會使用內建範例，不呼叫 AI，可以用來測試畫面。

## 部署到 Cloudflare Workers

```bash
python build.py           # 產生 dist/worker.js
```

1. 在 Cloudflare 後台建立 Worker，貼上 `dist/worker.js` 的內容。
2. 在 Worker 設定中新增 **Secret** `ANTHROPIC_API_KEY`（請用 Secret，不要寫進程式碼）。
3. 可選變數：`MODEL`（預設 `claude-sonnet-5-5`）、`EFFORT`（預設 `low`）。

## 注意事項

- 每次製造炸彈或按「我卡住了」都會呼叫付費 API，部署時建議在 Anthropic Console 設定花費上限。
- 請勿輸入個資或機密內容。
