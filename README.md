**English** · [繁體中文](README.zh-TW.md)

# DENBA 進銷存

A small dealer of **DENBA** electric-field machines ran purchases, sales, loaners and monthly profit in an Excel workbook full of formulas. This replaced it in July 2026: one Flask file and a web app made for the iPad. Counting stock is the easy part. The fiddly part is a brokered sale, where an agent (特許人) puts down a deposit and later gets it back together with a commission, minus two withholdings.

<img src="docs/img/sales.png" width="720" alt="Sales tab on an iPad: three unsettled brokered sales, the amount payable to each agent with a settle-all button, then this month's sales with gross profit">

All screenshots use invented demo data: made-up customers, serials and prices.

## One brokered sale, worked through

```mermaid
flowchart LR
  P["price 72,000"] --> D["deposit 70%<br/>50,400"]
  P --> C["commission 30%<br/>21,600"]
  C --> T["tax 10%<br/>2,160"]
  C --> H["NHI premium 2.11%<br/>456"]
  C --> N["net 18,984"]
  D --> R["payable to agent<br/>69,384"]
  N --> R
```

The app fills in every one of these from the price, and each can be edited by hand. 30% is the default commission and 12.11% the floor, because both withholdings (預扣稅款 and 二代健保補充保費) come out of it. If the agent gives the customer a discount from the list price, the deposit and withholdings stay on the list price and the discount comes out of the commission.

Unsettled deals add up per agent with a 全部結清 (settle all) button. A machine an agent takes against a deposit before selling it (特許領機) shows up as theirs in stock and becomes a sale with one tap.

## Loaners

<img src="docs/img/trials.png" width="720" alt="Trials tab: machines on loan grouped by direct rental and agent rental, with badges for days left and days overdue">

A machine can go out for seven days, a month, on agent rental or as a reservation, and each card counts down to overdue. Where a machine came from (bought, or borrowed from HQ by the month) is kept separate from how it is lent out. They used to be one field, so a machine only held from HQ sat in "on loan" with nobody having borrowed it.

## Month end

<img src="docs/img/report.png" width="720" alt="Report tab: bar chart of monthly sales and gross profit from July to December and a table with cost, commission, units and margin">

- Monthly sales and purchase statistics.
- One tap for a 9-sheet Excel workbook, written as values so iPad Quick Look shows the numbers.
- One tap for the 執行業務所得印領清冊 the accountant needs at tax time, filled into their own blank form (`tax_template.xlsx`).

Every screen is described in [docs/features.md](docs/features.md).

## Accounts and not losing data

- Each user sees only their own records, unless an admin points a second login at the same data.
- Password or passkey (Face ID, Touch ID). Sessions end after 30 idle minutes; 10 failed logins from one IP, or 20 on one user name, lock it for 15 minutes.
- Deletes name the exact record first. Deleting a machine asks you to type its serial.
- Users can restore their own snapshots; admins also get whole-database ones.

## Run it

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp deploy/denba.env.example denba.env   # set APP_USER, APP_PASSWORD, SECRET_KEY, DB_PATH, BACKUP_DIR
set -a; . ./denba.env; set +a
venv/bin/python server.py               # http://localhost:2026
```

The example file points at `/opt/denba`, so change or remove `DB_PATH` and `BACKUP_DIR` for a local run, and set `RP_ID` and `ORIGIN` to your own hostname for passkeys. The session cookie is marked Secure: browsers make an exception for `http://localhost`, anywhere else needs https.

The first start creates the admin from `APP_USER` and `APP_PASSWORD`; after that, users are managed under ⚙️ → 使用者管理. `python server.py export out.xlsx [user_id]` writes the workbook without the web app.

## In production

A Raspberry Pi 4 runs it from `/opt/denba` under systemd ([deploy/denba.service](deploy/denba.service)), listening on loopback behind a Cloudflare Tunnel. A nightly job (`deploy/denba-backup`) keeps 30 database snapshots and a fresh workbook, and a Windows scheduled task (`deploy/pull-backup.ps1`) copies them to OneDrive. Put an access policy such as Cloudflare Access in front of the hostname as a second lock.

Real business data never enters the repo: `seed_data.json` and `denba.env` are gitignored, and [seed_data.example.json](seed_data.example.json) shows the seed format. Without a seed the app starts empty.

## License

MIT, see [LICENSE](LICENSE).
