# 心境｜AI 個人化情緒舒緩情境生成器

「心境」是一個以 Streamlit 建立的互動式情緒陪伴原型。使用者可以選擇目前情緒、希望達到的狀態、圖片風格與偏好場景，並補充當下感受。系統會先產生個人化陪伴文字與圖片生成 Prompt，再依照 Prompt 生成情境圖片；使用者也可以修改 Prompt、重新生成內容，並留下文字與圖片評分及調整意見。

## 使用模型與技術

| 功能 | 服務／模型 | 用途 |
|---|---|---|
| 文字生成 | Groq：`openai/gpt-oss-120b` | 理解使用者輸入，產生情緒摘要、陪伴文字、圖片 Prompt、圖片情境概念與小行動 |
| 圖片生成 | Cloudflare Workers AI：`@cf/black-forest-labs/flux-1-schnell` | 根據文字模型產生的英文 Prompt 生成情境圖片 |
| 網頁介面 | Streamlit | 提供情緒輸入、結果呈現、Prompt 編輯、重新生成與回饋介面 |
| 程式語言 | Python | 串接模型 API、處理生成結果與回饋資料 |
| 資料處理 | Pandas | 將本次工作階段中的回饋整理並匯出為 CSV |

> 注意：`openai/gpt-oss-120b` 是 Groq 服務中使用的模型識別名稱；本專案的文字 API 呼叫是透過 Groq SDK，不是 OpenAI API。圖片生成則透過 Cloudflare Workers AI API。

## 系統流程

1. 使用者輸入目前情緒、希望達到的狀態、補充感受、圖片風格與偏好場景。
2. Groq 文字模型根據輸入產生五項內容：情緒摘要、陪伴文字、英文圖片 Prompt、中文圖片情境概念及一項可自行選擇的小行動。
3. 系統將英文圖片 Prompt 傳送至 Cloudflare Workers AI，由 FLUX.1 schnell 生成情境圖片。
4. Streamlit 同時呈現陪伴文字、情緒摘要、小行動與生成圖片。
5. 使用者可以編輯圖片 Prompt，只重新生成圖片；也可以根據回饋重新生成文字與圖片。
6. 使用者可分別評價文字與圖片，留下調整意見，並下載本次工作階段的回饋 CSV。

## 專案檔案

```text
emotion_relief_project/
├── app.py
├── requirements.txt
├── README.md
├── test_cloudflare_flux.py
├── cloudflare_flux_test.jpg       # 若保留 Cloudflare API 測試結果
└── screenshots/                   # 專題操作證據截圖
```

## 本機執行（Windows / PowerShell）

### 1. 建立並啟動虛擬環境

在專案資料夾開啟 PowerShell：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. 安裝依賴套件

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`requirements.txt` 包含：

```text
streamlit>=1.68.0
groq>=0.37.1
pandas>=3.1.2
```

### 3. 設定 API 憑證

本程式會依序從環境變數或 Streamlit Secrets 讀取以下設定；若未設定，也可以在 Streamlit 網頁左側的系統設定欄位輸入：

- `GROQ_API_KEY`：Groq API Key
- `CLOUDFLARE_ACCOUNT_ID`：Cloudflare Account ID
- `CLOUDFLARE_API_TOKEN`：具有 Workers AI 權限的 Cloudflare API Token

PowerShell 環境變數設定範例（只對目前 PowerShell 視窗有效）：

```powershell
$env:GROQ_API_KEY = "你的 Groq API Key"
$env:CLOUDFLARE_ACCOUNT_ID = "你的 Cloudflare Account ID"
$env:CLOUDFLARE_API_TOKEN = "你的 Cloudflare API Token"
```

也可以建立 `.streamlit/secrets.toml`，內容如下：

```toml
GROQ_API_KEY = "你的 Groq API Key"
CLOUDFLARE_ACCOUNT_ID = "你的 Cloudflare Account ID"
CLOUDFLARE_API_TOKEN = "你的 Cloudflare API Token"
```

### 4. 啟動應用程式

```powershell
streamlit run app.py
```

瀏覽器通常會開啟：`http://localhost:8501`。

## 部署至 Streamlit Community Cloud

1. 將專案程式碼推送至自己的 GitHub repository。
2. 前往 [Streamlit Community Cloud](https://share.streamlit.io/) 並建立 App。
3. 選擇 GitHub repository、分支與 `app.py` 作為主程式。
4. 在 App 的 Secrets 設定中加入以下 TOML 內容：

   ```toml
   GROQ_API_KEY = "你的 Groq API Key"
   CLOUDFLARE_ACCOUNT_ID = "你的 Cloudflare Account ID"
   CLOUDFLARE_API_TOKEN = "你的 Cloudflare API Token"
   ```

5. 部署完成後，開啟公開網址，實際測試文字生成、圖片生成、Prompt 修改與回饋功能。

**憑證安全：** 不可將真實 API Key、API Token 或 `secrets.toml` 推送至 GitHub。建議在專案根目錄建立 `.gitignore`，至少加入：

```gitignore
.venv/
__pycache__/
*.py[cod]
.streamlit/secrets.toml
.env
```

## 測試情境

| 情境 | 目前情緒 | 目標狀態 | 測試重點 |
|---|---|---|---|
| A | 焦慮 | 平靜 | 輸入明天有重要報告、擔心準備不足；檢查陪伴文字與圖像是否呈現安定感 |
| B | 低落 | 愉悅 | 輸入今天發生不順、希望看到溫暖有希望的畫面；檢查是否接納情緒而非強迫正向 |

兩組情境已由使用者實際測試，Groq 文字生成與 Cloudflare 圖片生成皆成功，生成結果大致符合情境需求。正式報告可再加入實際操作截圖與測試觀察。

## 功能與限制

- 支援選擇目前情緒、目標狀態、圖片風格與偏好場景。
- 支援陪伴文字、情緒摘要、小行動與圖片生成。
- 支援修改圖片 Prompt 並單獨重新生成圖片。
- 支援參考使用者調整意見重新生成文字與圖片。
- 支援文字與圖片分開評分、文字回饋及 CSV 匯出。
- 回饋資料目前只保存在 Streamlit 當前工作階段；重新啟動或工作階段結束後，不保證保留。
- 危機語句偵測僅是簡易關鍵字防護，不是完整心理風險評估。
- 本工具僅供日常情緒整理與情境想像，不提供心理疾病診斷或治療，也不能取代專業協助。
- 使用者輸入會傳送至 Groq 與 Cloudflare 進行模型處理；請避免輸入姓名、電話、住址等可識別個人身分的資訊。
- API 使用量與額度依 Groq、Cloudflare 各自的帳戶方案及服務規範為準。
