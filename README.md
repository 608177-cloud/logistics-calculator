# 日翊大肚倉醫藥配送系統（Streamlit 版）

由原 React／Firebase 版移植，**功能、計算公式、密碼權限都相同**，可放 GitHub、部署到 Streamlit Community Cloud。

## 功能對照
| 項目 | 說明 |
|---|---|
| 登入 | 日翊 888｜正光 常溫 111～119／GDP 211～219｜大樹 311～319／411～419｜佑全 511～519／611～619；手機點密碼欄跳數字鍵盤 |
| 運務士登入 | 只顯示「運務士專區」，且只看到自己那台車的路線 |
| ① 時間與箱數 | 常溫／GDP 版面不同；儲存後同步手輸專區；第一家店填「到店時間」→ 自動帶入「至第一店時間」 |
| ② 拍照上傳 | 每間門市各自拍照／多選上傳，自動縮小到最長邊 1280 像素並存雲端，記錄店名 |
| ③ 門市簽名 | 手指簽名（iPhone／Android 觸控），可「刪除重簽」；常溫與 GDP 路線各自獨立，同店名不衝突 |
| 配送彙整表 | 18 欄、當日總計、可改欄位（清空＝恢復自動計算）、新增／刪除路線 |
| 手輸專區 | 含「回收」欄（不計入合計箱數）、專車型／配送商／進貨日、套用排程店名 |
| 查詢區 | 日／月彙整、下載 Excel；照片與簽名依門市、車型篩選，可單張或整批 ZIP 下載 |
| 設定（日翊） | 車輛與排程、**新增專車儲存時詢問開始日期**（之前不出車、之後自動帶入）、18 個欄位標題 |
| 雲端同步 | Firestore；多人同時存檔用「交易」，只改自己改的路線／格子，不會互相覆蓋 |

## 一、放上 GitHub
```bash
cd pharma
git init && git add . && git commit -m "pharma delivery streamlit"
git branch -M main
git remote add origin https://github.com/<你的帳號>/<repo名稱>.git
git push -u origin main
```
`.streamlit/secrets.toml` 已在 `.gitignore`，**不會**被上傳（內含金鑰，請勿手動加入）。

## 二、準備 Firestore 金鑰（沿用原 Firebase 專案即可，資料路徑相同，舊資料直接看得到）
1. Firebase 主控台 → ⚙ 專案設定 → **服務帳戶** → 「產生新的私密金鑰」，下載 JSON。
2. Firestore Database 需已建立（原 React 版用的就是）。
3. 打開 `.streamlit/secrets.toml.example`，照格式把 JSON 內容填成 `[firebase]` 各欄位。

## 三、部署到 Streamlit Community Cloud
1. 到 https://share.streamlit.io → **Create app** → 選剛剛的 GitHub repo、分支 `main`、主程式 `app.py`。
2. **Advanced settings → Secrets** 貼上第二步填好的內容（含 `[firebase]`、`app_id`、`app_secret`）。
3. Deploy。完成後把網址傳給運務士；手機請用 **Safari 或 Chrome** 開啟（不要在 LINE 內開），首次拍照按「允許」。

> 沒設定 Secrets 時會進「本機模式」（資料只存在伺服器暫存檔，重開機會消失、也不會多人同步），畫面上方會以紅色標示。

## 本機試跑
```bash
pip install -r requirements.txt
streamlit run app.py
python -m pytest -q tests        # 自動測試
```

## 使用上和 React 版不同的地方
- 畫面不會即時跳動：別人存檔後，按右上角「🔄 更新」或任何操作就會看到最新資料。
- 表格（箱數、彙整表）改成「改好後按儲存」，不是每打一個字就寫雲端。
- 重新整理網頁免重新登入（網址帶簽章）；按「登出」會清除。
- 若不再使用 React 版，可把 `firestore.rules`（全部拒絕）發佈到 Firebase，避免有人用網頁金鑰直連資料庫。**React 版仍在使用時請勿發佈。**
- 里程：先以直線估算，背景向 OSRM 查實際道路里程，查到後存雲端、之後不重查；門市座標可在「設定」維護。
