[English](README.md) · **繁體中文**

# DENBA 進銷存

一家賣 **DENBA** 電場機的小經銷商，原本用一本塞滿公式的 Excel 管進貨、銷售、試用和每月損益。2026 年 7 月換成這套：一個 Flask 檔案，加上為 iPad 做的網頁 app。算庫存很簡單，麻煩的是居間特許：特許人先放保證金，結清時拿回保證金和佣金，佣金還要扣掉兩筆代扣款。

<img src="docs/img/sales.png" width="720" alt="iPad 上的銷售頁：三筆未結清的居間特許、各特許人的應付金額和全部結清按鈕，下面是本月銷售與毛利">

截圖全部是假資料：客戶、貨號、價格都是編的。

## 一筆居間特許怎麼算

```mermaid
flowchart LR
  P["售價 72,000"] --> D["保證金 70%<br/>50,400"]
  P --> C["佣金 30%<br/>21,600"]
  C --> T["預扣稅款 10%<br/>2,160"]
  C --> H["補充保費 2.11%<br/>456"]
  C --> N["實付佣金 18,984"]
  D --> R["應付特許人<br/>69,384"]
  N --> R
```

這幾個數字 app 都會從售價自動帶出來，每一欄也能手改。佣金預設 30%，下限 12.11%，因為預扣稅款和二代健保補充保費都從佣金扣。特許人自己給客戶折扣的話，保證金和代扣款照原價算，折掉的部分由佣金吸收。

沒結清的案子會按特許人加總，可以一次「全部結清」。特許人成交前先繳保證金領走的機台（特許領機），庫存裡會標在他名下，賣掉時點一下就轉成銷售。

## 試用與出租

<img src="docs/img/trials.png" width="720" alt="試用頁：租借中的機台分成直租和特許租用，標示剩幾天或逾期幾天">

機台可以七天租、月租、特許租用或先預約，每張卡都倒數到期日。「機台哪來的」（自己進的，或跟總部月租的）和「怎麼借出去的」分成兩個欄位。以前混在一起，一台只是跟總部借來放著的機器會出現在「租借中」，其實根本沒人借走。

## 月底

<img src="docs/img/report.png" width="720" alt="月報頁：7 到 12 月銷售與毛利的長條圖，下面是成本、佣金、台數和毛利率的表格">

- 每月銷貨統計和進貨統計。
- 一鍵匯出 9 個工作表的 Excel，寫的是數值不是公式，iPad 快速預覽才看得到數字。
- 一鍵產出報稅要給會計師的執行業務所得印領清冊，直接填進會計師給的空白表格（`tax_template.xlsx`）。

每個畫面的細節寫在 [docs/features.zh-TW.md](docs/features.zh-TW.md)。

## 帳號與資料保全

- 每個帳號只看得到自己的資料，除非管理員讓第二個登入帳號共用同一份。
- 密碼或 passkey（Face ID、Touch ID）登入。閒置 30 分鐘登出；同一 IP 錯 10 次、或同一帳號錯 20 次，鎖 15 分鐘。
- 刪除前會列出是哪一筆；刪機台要自己打一次貨號。
- 使用者可以還原自己的快照，管理員另外有整個資料庫的快照。

## 跑起來

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp deploy/denba.env.example denba.env   # 設 APP_USER、APP_PASSWORD、SECRET_KEY、DB_PATH、BACKUP_DIR
set -a; . ./denba.env; set +a
venv/bin/python server.py               # http://localhost:2026
```

範例檔裡的路徑指向 `/opt/denba`，本機試跑要改掉或刪掉 `DB_PATH` 和 `BACKUP_DIR`；要用 passkey 的話，`RP_ID` 和 `ORIGIN` 換成自己的網域。登入 cookie 設了 Secure：瀏覽器對 `http://localhost` 有例外，其他位址都要走 https。

第一次啟動會用 `APP_USER`、`APP_PASSWORD` 建管理員帳號，之後的帳號在 ⚙️ → 使用者管理裡設。`python server.py export out.xlsx [user_id]` 不開網頁也能匯出活頁簿。

## 正式環境

跑在一台 Raspberry Pi 4 的 `/opt/denba`，由 systemd 管理（[deploy/denba.service](deploy/denba.service)），只聽本機，對外走 Cloudflare Tunnel。每晚排程（`deploy/denba-backup`）保留 30 份資料庫快照和一份最新活頁簿，Windows 排程工作（`deploy/pull-backup.ps1`）再抓到 OneDrive。建議在網域前面加 Cloudflare Access 之類的存取政策，多一道鎖。

真實營業資料不進 repo：`seed_data.json` 和 `denba.env` 都在 gitignore 裡，種子資料的格式看 [seed_data.example.json](seed_data.example.json)。沒有種子檔就從空白開始。

## 授權

MIT，見 [LICENSE](LICENSE)。
