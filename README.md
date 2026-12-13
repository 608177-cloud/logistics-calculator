# 日翊大肚倉醫藥配送入口（Python 版）

Gemini 版的全部畫面與功能，登入、權限、資料儲存與多人同步改由 Python 伺服器處理。

## 檔案說明
| 路徑 | 內容 |
|---|---|
| `main.py` | Python 伺服器（API） |
| `backend/` | 密碼與權限、資料庫（SQLite / Firestore）、登入後下發的營運資料 |
| `static/` | 已建置好的網頁，部署時不需要 Node |
| `frontend/` | 畫面原始碼（原 Gemini 程式＋轉接層），改畫面時才需要 |
| `tests/` | 瀏覽器自動測試 |

注意：畫面本身仍是網頁程式（JavaScript）。要改畫面：改 `frontend/App.original.jsx` 後執行 `npm install && npm run build`。
`backend/private_data.json` 與 `frontend/App.original.jsx` 含司機姓名、車牌、運費，程式庫請設為**私有**。

## 在自己電腦試用
```
pip install -r requirements.txt
python main.py
```
瀏覽器開 http://localhost:8080 ，資料存在 `data/pharma.db`。
同一網路的手機可連 `http://電腦IP:8080`（此方式沒有加密，只適合試用）。

## 部署到 Google Cloud Run
先把 `專案ID` 換成您的 GCP 專案（需已啟用計費）。
```
gcloud config set project 專案ID
gcloud services enable run.googleapis.com firestore.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
gcloud firestore databases create --location=asia-east1        # 專案已有資料庫可略過

gcloud iam service-accounts create pharma-run
gcloud projects add-iam-policy-binding 專案ID \
  --member=serviceAccount:pharma-run@專案ID.iam.gserviceaccount.com --role=roles/datastore.user

gcloud run deploy pharma-delivery --source . --region asia-east1 \
  --service-account pharma-run@專案ID.iam.gserviceaccount.com \
  --allow-unauthenticated --max-instances=1 --concurrency=200 --memory=1Gi \
  --set-env-vars SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))")
```
完成後畫面會顯示網址，手機直接開啟即可。

**`--max-instances=1` 不可拿掉**：多人同步依靠單一主機的記憶體索引，多台會造成資料看起來不一致。
更新版本時請避開出車時段，新舊版本交接的幾秒內可能短暫不同步。

## 密碼
預設與原版相同。可用環境變數修改（必須是 3 碼數字，因為登入畫面限制 3 碼）：
`ADMIN_PASSWORD`、`PWD_ZG_NORMAL`、`PWD_ZG_GDP`、`PWD_DS_NORMAL`、`PWD_DS_GDP`、`PWD_YQ_NORMAL`、`PWD_YQ_GDP`
（倉別為「第一台車」的密碼，第 2~9 台依序 +1）。
3 碼密碼放在公開網址上很弱，系統已限制嘗試次數，但建議盡快改為較長密碼或加上公司帳號驗證。

## 舊資料
Gemini 環境裡已經輸入的資料存在 Gemini 的 Firebase，不會自動搬過來。
10/16～12/12 歷史資料可用「配送明細 → 匯入歷史資料」重新載入。
