# MissedSignal v1.1.0 · 漏報排查

v1.1.0 改善重播工作區：保留所選執行及基準／試驗區別、支援按證據編號或缺失欄位搜尋，窄螢幕可橫向捲動證據表，保留完整時間戳。分析結果、資源上限及依賴版本不變。

v1.0.2 升級 FastAPI 0.135.4 及 Starlette 1.11.2，處理已報告的依賴漏洞；原有重播及本機防護維持不變。詳見[依賴安全維護及驗證](docs/DEPENDENCY_SECURITY.md)。

v1.0.1 對較大型的重播工作採用時間索引，小型工作保留直接掃描。原有證據判定及資料上限不變，毋須 Rust。新版離線面試套件及 PDF 已更新；較早的截圖與報告保留作歷史示例。詳見[引擎、驗證及回退](docs/INDEXED_REPLAY.md)。

本版 checkout 的可選本機 MCP 與偵測覆核 Skill 使用 v1.1.0 引擎，預設只接受合成案例，不連接真實 SIEM 或部署規則。獨立 mcp-v1.0.0 正式標籤仍固定使用 v1.0.1 引擎，本次不重新發佈該標籤。[安裝及使用範圍](docs/MCP.md)。MCP 依賴與網頁應用程式分開。

[English overview](README.md) · [English technical guide](docs/TECHNICAL.md) · [八個工具的示範及截圖](https://github.com/adrianckc/SOC-Investigation-Portfolio/blob/main/README.zh-HK.md)

**協助分析員查明 SIEM 為何沒有發出警報。**

**四平台離線模擬**　IBM QRadar · Microsoft Sentinel · Splunk · Elastic

這是獨立開發的模擬項目。平台名稱代表匯出檔案的格式。所有示範都使用合成資料，毋須 SIEM 帳戶、真實日誌或本機模型。測試只核實已列出的情境，沒有連接正式環境、執行即時查詢或修改保安設定。

## 為何 10:05 執行的規則偵測不到這次登入？

選擇 [`01 Late arrival`](examples/01%20Late%20arrival.json)。EV-01 在 10:01 UTC 發生，直至 10:08 才能查到。10:05 執行規則時事件仍未出現，到 10:10 時又已超出五分鐘的搜尋時段。打開執行時間線，對照實際紀錄及試算結果。

**預期結果**

兩項事件、三次執行，其中一次受延遲影響。試算命中一次，仍需警報紀錄才可確認是否成功送達。

## 用 Docker Compose 啟動

使用 Linux 容器及支援 `--wait` 的 Docker Compose v2。首次建置會下載指明版本的 Python 基礎映像、套件、Chromium 無頭瀏覽器及中日韓字型。完成建置後即可離線操作示範。

```sh
git clone https://github.com/adrianckc/MissedSignal-Public.git
cd MissedSignal-Public
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
```

開啟 [http://127.0.0.1:8765](http://127.0.0.1:8765)。可打開[互動示範](http://127.0.0.1:8765/demo)單獨重播。要示範八個工具的整合流程，可另行啟動 [ClosureLens](https://github.com/adrianckc/ClosureLens-Public)。

預設只在 `127.0.0.1:8765` 提供服務。如連接埠已被佔用，啟動前可把環境變數 `MISSEDSIGNAL_PORT` 改為其他可用連接埠，並同步修改網址及驗證指令。完成後執行 `docker compose down`。已下載的報告及瀏覽器儲存的資料仍可能保留。

容器使用 UID 10001，根檔案系統唯讀，暫存資料寫入 `/tmp`。Compose 移除 Linux capabilities 並禁止提升權限。[建置清單](.dockerignore)限制交給建置工具的檔案。系統供單一本機用戶使用，請避免對外開放。

## 用 Python 重現首個個案

在這個目錄建立並啟用 Python 3.12 虛擬環境。第二行會輸出 JSON 分析結果，第三行會啟動網頁。按 Ctrl+C 停止服務。

```sh
python -m pip install -r requirements-runtime.txt
python app.py "examples/01 Late arrival.json"
python app.py
```

## 程式架構與資料流程

1. React 及 TypeScript 介面向本機 `app.py` 發出請求。[已建置的前端](static/)可直接使用，啟動時毋須安裝 Node.js。
2. 重播會讀取不同格式的事件匯出檔，透過 `POST /analyze` 比較規則執行時段與已記錄的觀察結果。 四種模擬資料分別採用 QRadar 的 `events`、Sentinel 的 `tables`、Splunk 的 `results` 及 Elastic 的 `hits.hits` 結構。
3. `adapters.py` 讀取匯出格式，`engine.py` 重建事件何時可見及規則搜尋時段。`diagnostics.py` 分析可能同時存在的成因，`benchmark.py` 重播回歸測試個案。把指定範圍的結果交給 ClosureLens 獨立覆核。
4. `reporting.py` 產生英文和香港繁體中文報告。作出決定前，請核對原始證據及收集範圍。

| 本機 API | 用途 |
| --- | --- |
| `GET /health/ready` | 檢查服務能否接收個案 |
| `GET /examples`、`GET /schema` | 查看示範個案和欄位要求 |
| `POST /analyze` | 提交個案 JSON，重現分析結果 |
| `POST /reports/html`、`POST /reports/pdf` | 傳入 `case` 和 `options`，將 `language` 設為 `en` 或 `zh-HK`，將 `masked` 設為 `true` |

本機 POST 請求使用 JSON，並須加入 `X-Local-Review: 1` 標頭。以 Python 直接產生 PDF 需要下列瀏覽器套件。

## 如何驗證

安裝 `requirements-runtime.txt` 所列的 Python 套件後，保持預設 Compose 服務運行，在原始碼目錄執行 `python doctor.py --port 8765 --require-ai-off --pdf`。這項測試會核實服務狀態、模擬資料重播、預設關閉 AI，以及中英文 HTML 和 PDF 輸出。

開發測試使用 Python 3.12 及 Node.js 22。Linux 可能需要另裝 Chromium 的系統套件。Windows 的瀏覽器測試會使用 Microsoft Edge。

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python benchmark.py --check
python rulebook.py check --require-approved
python portfolio.py check
npm ci --ignore-scripts
npm run build
python -m pip install -r requirements-pdf.txt
python -m playwright install --only-shell chromium
python smoke.py
```

[部署詳情](DEPLOYMENT.md)另有離線示範包、健康檢查及選用本機模型的操作說明。

## 選用本機 AI

分析、報告和測試預設都可以在關閉 AI 的情況下運作。若希望取得補充提示，可在本機啟動已安裝模型的 Ollama，或支援 `/v1/chat/completions` 的本機服務。在新的 PowerShell 視窗把下列模型名稱改成已安裝的名稱。分析結果由規則引擎獨立計算。

```powershell
$env:SOC_LOCAL_MODEL = 'your-installed-local-model'
$env:SOC_LOCAL_PORT = '11434'
python app.py
```

關閉該視窗，在沒有設定 `SOC_LOCAL_MODEL` 的環境重新啟動即可回復預設模式。要在容器內選用 Ollama，可參考 [compose.ollama.yaml](compose.ollama.yaml)，設定 `MISSEDSIGNAL_MODEL`，以 `-f compose.yaml -f compose.ollama.yaml` 同時載入兩份設定。模型需要預先存放在該服務的專用資料卷，預設建置不會下載模型權重。請先核對模型服務設定，並只使用合成資料。

## 私隱、署名及授權

請勿將真實個案、匯出檔案、憑證或公司資料加入 Git、公開討論或截圖。即使報告已遮蔽識別資料，分享前仍須核對內容。

作者為 [Adrian Choy（@adrianckc）](https://github.com/adrianckc)。原創部分採用 [PolyForm Noncommercial 1.0.0](LICENSE)。在[條款](https://polyformproject.org/licenses/noncommercial/1.0.0)許可的範圍內，可作非商業使用、修改及分享。轉發時請附上條款或網址，並保留[指定署名](NOTICE)。商業用途請先與作者另議。[第三方內容](THIRD_PARTY_NOTICES.md)沿用各自的授權。
