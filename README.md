# Peejay: costing sheets for a transformer manufacturer

A web app that replaces a folder of ten years of Excel costing files. For every client and product it works out the
weight of each part (bobbin, primary, secondary...) from the weights the workshop measures, adds wastage and rates, and
gives the total and selling price, live as you type.

**Live demo:** https://peejay-demo-lqpz.onrender.com
**Demo login:** password `peejay1234` (dummy data only)

![Clients](docs/screenshots/1-clients.png)
![Costing sheet](docs/screenshots/2-sheet.png)
![Search](docs/screenshots/3-search.png)
![How a value was worked out](docs/screenshots/4-explain.png)

<!-- screenshots: put images in docs/screenshots and add them here, for example:
![Client page](docs/screenshots/client-page.png) -->

## Why it exists

Each costing sheet was a hand-made Excel file, one per product per client, with the same calculation copied by hand each
time. Finding an old sheet meant opening folders one by one, and one wrong cell (a `#REF!`) silently broke a price.

## What it does

- **Clients and products**, with details you choose (date, region, colour, voltage...). Saved attributes are offered in a
  dropdown, and can be renamed or removed without losing the values already entered.
- **The costing sheet:** enter combined weights such as "Bobbin + Pri + Scy"; the app works out each part by subtraction,
  in any order, and shows *how* it got each value so a person can check it. Wastage, rates, other costs, extra lines,
  a total and a selling price follow. Any single amount can be overridden without changing the rest.
- **Search:** one box searches client names, details, products and the text inside every saved sheet (every word must
  match), with a client picker, product-name search, any number of attribute filters and A-Z / Z-A sorting.
- **Recycle bin** for clients and products (nothing important is deleted by accident), editing and renaming everywhere,
  **print / PDF** of a finished sheet, and a read-only view for looking things up.
- **Excel importer** that reads the old files (details below).

## How it fits together

![Architecture: browser, FastAPI backend, database, and the Excel importer](docs/architecture.svg)

- The **React screens** talk to the **FastAPI backend** only through `/api` (JSON). The backend is the single place that
  checks the login, applies the rules and does the calculations.
- The **database** holds clients, products, saved sheets (every Save is a new version) and attributes. An older database
  is upgraded automatically when the backend starts.
- The **Excel importer** is a separate command-line tool. It reads the old files, reuses the same calculation code to check
  each sheet's total, and writes to the database only when told to (`--commit`).
- For the online demo the screens and the backend are packed into one Docker image that starts with made-up data.

## How the weights are worked out

The workshop weighs assemblies, not single parts:

| Row | Weight | Nos | Per piece |
|---|---|---|---|
| Bobbin | 2.4 | 8 | 0.3 |
| Bobbin + Pri | 5.2 | 4 | 1.3 |
| Bobbin + Pri + Scy | 3.8 | 2 | 1.9 |

Each row is a set of parts with a total. Where one set sits inside a bigger one, the difference is a new fact:
Pri = 1.3 - 0.3 = 1.0, Scy = 1.9 - 1.3 = 0.6. This repeats until nothing new can be worked out, so rows can be
entered in any order. If the data is not enough (for example only Bobbin and Bobbin + Pri + Scy), the app says exactly
what is missing instead of guessing, and lets you type one value. The logic is in `backend/costing.py` and is tested
against numbers from real sheets.

## Tech

FastAPI, SQLAlchemy and SQLite (PostgreSQL-ready) on the backend; React and Vite on the frontend; pytest for the
backend and Vitest with Testing Library for the screens; Docker for the demo. `npm audit` reports 0 vulnerabilities.

## Run it on your computer

You need Python 3.10 or newer and Node 20 or newer.

```powershell
cd backend
pip install -r requirements-dev.txt
python -m uvicorn main:app --reload        # http://127.0.0.1:8000/docs
```
In a second terminal:
```powershell
cd frontend
npm install
npm run dev                                 # http://localhost:5173
```
On a fresh copy the password is `admin`. To set your own, run this once in the `backend` folder:
```powershell
python make_password_hash.py --save         # asks for a password; stores only its hash in backend/.env (private, git-ignored)
```
Then restart the backend. Online the password must be set properly (see Security).

## Tests

```powershell
cd backend
python -m pytest                            # 50 tests: calculations, API, search, recycle bin, importer, security, demo data
cd ..
python scripts/run_e2e.py                   # 5 screen tests that click through the real screens (needs npm install once)
```
The tests use their own throw-away databases and never touch `peejay.db`.

## Importing the old Excel files

```powershell
cd backend
python importer.py "D:\path\to\a client folder"            # dry run: reads everything, writes import_report.csv, changes nothing
python importer.py "D:\path\to\a client folder" --commit   # really imports
```
- The Excel files are only read, never changed. Running it again skips files already imported.
- It finds the sections by their labels (Actual, Wastage %, Rate, Total, Selling price), not by fixed cells, so the
  differently laid-out files work, and it reads stored values so `#REF!` cells do no harm. It reads `.xlsx` and `.xls`
  and both layouts seen so far (the main coil sheet, and the simple item / weight / rate / amount sheet).
- **Every imported sheet is checked:** the app recalculates it and compares with the total in the Excel file. The report
  says which match, which need a look, and which were not understood (those are kept as a product with the file name,
  so nothing is lost). The client is the folder name; in a one-letter folder it is taken from the file name and marked
  for review. Sheets of the same product at different dates become versions, newest last.
- **Try it on made-up files first** (no company data needed):
  `python make_dummy_excel.py "C:\\somewhere\\new_folder"` makes a practice folder, then run the importer on it.
- **Share a report safely:** `--anonymize` replaces client, product and file names by numbers and removes every price,
  keeping the status of each sheet.
- Status: built and tested on made-up files copying the real layouts. Run a dry run on a real client folder first and
  read the report before using `--commit`.

## Security

- The admin password is stored only as a salted PBKDF2 hash (`python make_password_hash.py --save` keeps it in the private,
  git-ignored `backend/.env`; without `--save` it prints the hash for a hosting dashboard), never as text.
- Login gives a signed token that expires after 12 hours; five wrong passwords lock that address out for five minutes.
- With `PEEJAY_ENV=production` the server refuses to start unless `ADMIN_PASSWORD_HASH` and a `SECRET_KEY` of at least
  32 characters are set, and the local default password stops working.
- Real data stays out of this repository: `.gitignore` excludes databases, Excel files and import reports, and
  `python scripts/check_before_push.py` checks before you push. Copy `scripts/private_words.example.txt` to
  `scripts/private_words.txt` (git-ignored) and list real client names there: the check then also looks for those words in every file.

## Search speed

`python scripts/benchmark_search.py` makes 10,000 made-up products with about 20,000 saved sheets (29 MB) in a temporary
database and times the searches. One run, on a development machine; run it on yours for your own numbers:

| Search | Before tuning | After |
|---|---|---|
| Client name or detail | 6 ms | 5 ms |
| Product name | 19 ms | 20 ms |
| Attribute filter (colour = red, 2,481 hits) | 202 ms | 40 ms |
| Words inside every saved sheet (10,000 hits) | 268 ms | 112 ms |
| Word that does not exist anywhere | 53 ms | 47 ms |
| Words inside one client's sheets | 7 ms | 5-10 ms |

The gain came from letting the database count, sort and page the results, instead of loading every match, and from a
cheap text pre-check before the exact attribute test. Searching inside sheets still scans text; with PostgreSQL a
trigram index (`pg_trgm`) would be the next step if the data ever grew far beyond this.

## Putting the demo online (made-up data only)

The company's real data is never deployed. The online demo starts from made-up clients and products (`backend/demo_data.py`).

1. Push the repository to GitHub (after `python scripts/check_before_push.py`).
2. On Render: New > Blueprint, choose the repository (it reads `render.yaml` and the `Dockerfile`).
3. When asked, set `ADMIN_PASSWORD_HASH` to the output of `python backend/make_password_hash.py`. The demo holds only
   made-up data, so you can put the demo password in this README for visitors.

On Render's free plan the service goes to sleep after 15 minutes without visitors and takes about a minute to wake, and
its local files (including the SQLite file) are lost on restart. For this demo that is fine: it starts again with fresh
made-up data. The first deploy has not been run yet, so expect to adjust small things.

## Layout

```
backend/    FastAPI app: main.py (API), costing.py (calculations), importer.py, security.py, db.py, demo_data.py, tests
docs/       architecture.svg and screenshots
frontend/   React screens (src/) and screen tests (e2e/)
scripts/    run_e2e.py, benchmark_search.py, check_before_push.py
Dockerfile, render.yaml    the online demo
```

## Limits and next steps

- One admin login; no audit log of who changed what.
- The original Excel file is remembered by name but cannot yet be downloaded from the app.
- Print / PDF uses the browser's print dialog ("Save as PDF").

## Timing: Excel vs this app

<!-- Fill in with a stopwatch on 5 real sheets (seconds from opening to a finished price): -->

| Sheet | Excel | This app |
|---|---|---|
| 1 | | |
| 2 | | |
| 3 | | |
| 4 | | |
| 5 | | |
| **Average** | | |
