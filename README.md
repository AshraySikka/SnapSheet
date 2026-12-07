# SnapSheet

Take a photo of a paper record, get a checked spreadsheet. Built for small businesses that still run on paper: restaurant tip splits, salon day sheets, cleaning timesheets, trades job sheets and shop cash counts.

How it works:

1. Sign in.
2. Pick the sheet type, then take a photo or upload one. Preview it, rotate it or replace it.
3. The photo is saved first. Then AI reads it (Claude first, OpenAI if Claude fails). If reading fails, the photo stays and you can try again or enter the data by hand.
4. Review the photo next to an editable table. Unclear cells are highlighted.
5. Python checks the math when the record loads and after every edit.
6. You approve it. Problems need an explicit "Approve anyway".
7. Search your history, open a record, download Excel, or delete it for good.

SnapSheet checks arithmetic only. It does not give legal, tax or employment advice and does not check compliance with any law.

## What you need

- Python 3.11 or newer (tested on 3.13)
- Node.js 22 LTS, or 20.19 and newer (Vite 8 needs one of these)

## Quick start on a Mac

Terminal window 1 (backend):

```bash
cd snapsheet
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
python manage.py migrate
python manage.py runserver
```

Terminal window 2 (frontend):

```bash
cd snapsheet/frontend
npm install
npm run dev
```

Open http://localhost:5173, create an account, and tap **Try a sample sheet** on any card. Samples need no API key.

## Quick start on Windows (PowerShell)

Window 1 (backend):

```powershell
cd snapsheet
copy .env.example .env
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
python manage.py migrate
python manage.py runserver
```

If PowerShell refuses to run `Activate.ps1`, run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
(or use Command Prompt with `.venv\Scripts\activate.bat`).

Window 2 (frontend):

```powershell
cd snapsheet\frontend
npm install
npm run dev
```

Open http://localhost:5173.

Next time you only need the last command in each window (activate the venv first in window 1).

## Add your Claude and OpenAI keys

Open `.env` in the repo root and fill in one or both:

```
ANTHROPIC_API_KEY=your-anthropic-key
OPENAI_API_KEY=your-openai-key
```

Then stop Django (Ctrl+C) and start it again with `python manage.py runserver`. Keys stay on the server. They are never sent to the browser and never logged.

- Claude is tried first (`CLAUDE_VISION_MODEL`, default `claude-sonnet-5-5`, effort from `CLAUDE_EFFORT`, default `medium`).
- OpenAI is used if Claude has no key, errors, is rate limited, times out after 60 seconds, refuses, gets cut off, returns output that fails the schema, or finds zero rows (`OPENAI_VISION_MODEL`, default `gpt-6-luna`).
- There are no other retries. If both fail, you see a plain message and the photo is kept.
- With no keys at all, uploads still work and you can enter the data by hand.

## Open it on your phone

Your phone and computer must be on the same Wi-Fi.

1. Find your computer's local IP address.
   - Mac: `ipconfig getifaddr en0`
   - Windows: run `ipconfig` and look for "IPv4 Address" under your Wi-Fi adapter.
   Say it is `192.168.1.20`.
2. Add it to `.env`:
   ```
   ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20
   CSRF_TRUSTED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://192.168.1.20:5173
   ```
3. Restart Django (same command as before).
4. Start the frontend so other devices can reach it: `npm run dev -- --host`
5. On the phone, open `http://192.168.1.20:5173`.

Notes:
- Windows may ask whether Node can use the network. Allow it on private networks.
- Django stays on 127.0.0.1. The phone only talks to Vite, which passes `/api` to Django. The proxy keeps the browser's Host header (`changeOrigin: false`), so the CSRF origin check passes. This was tested through a non-localhost address.
- **Take photo** opens the phone camera through a normal file input, so it works over plain http on your Wi-Fi.

## Tests

Backend (97 tests: math, API, ownership, approval rules, uploads, file deletion, Excel, AI fallback with mocks):

```bash
cd backend
python manage.py test
```

Frontend type check and production build:

```bash
cd frontend
npm run typecheck
npm run build
```

Live smoke test against the running servers (run from the repo root with the venv active):

```bash
python scripts/smoke_test.py
python scripts/smoke_test.py --base http://192.168.1.20:5173
```

It registers a throwaway user; checks CSRF, a sample sheet, edits, approval, search and both Excel exports (opening the workbooks); uploads a photo and tries to read it; then deletes everything it made.

## The checks

Every amount is a Python `Decimal` and travels as a string. A blank cell is never treated as zero, except an empty salon extra charge and a trades category with no lines and no total, as the rules say. Checks never change a value.

| Sheet | Checks |
| --- | --- |
| Restaurant tip split | Shares add up to the pool. After you answer "Were tips split by hours?" with Yes, each share is compared with a whole-cent split by hours (round down, leftover cents to the largest remainders, ties by row order). **Apply calculated shares** asks before it changes anything. |
| Salon daily services | Each row total = service + tip + extra. Row totals add up to the grand total. |
| Cleaning timesheet | Hours = end minus start minus break, to 2 decimals. Overnight shifts get a warning. The same start and end, or a shift over 16 hours, get a warning. A break longer than the shift is a mismatch. A blank break cannot be checked (enter 0). Row hours add up to the total. |
| Trades job sheet | Quantity x rate = line total when both exist. Each category total, then grand = labour + materials + expenses. |
| Shop cash count | Count x value = line total. Lines add up to the counted total. Expected = opening + sales - refunds - expenses. Variance = counted - expected (positive is over, negative is short), compared with the paper. |

Results are `pass`, `mismatch`, `warning` or `cannot_check`, each with a plain message, the expected value, the paper value, the difference and the cells involved. Tolerance: $0.01 per row, $0.02 for totals, 0.02 h for hours.

## Approval rules

The server re-runs every check inside a transaction when you approve. Approval is blocked when:

- there are no rows,
- a required field is blank,
- a value is not a valid number, date or time,
- a low-confidence cell was neither edited nor marked **Looks right**.

Mismatches and items that could not be checked need **Approve anyway**, with an optional note. Warnings do not. Editing an approved record sends it back to Needs review.

Required fields: the date on every sheet, plus:
- tip split: tip pool; each row's name and tip share
- salon: each row's staff, service amount and row total
- timesheet: each row's name, start and end
- trades: a job number or a client; each line's item, category and line total
- cash count: each line's denomination, count and value each

## Privacy

- Uploads are checked by decoding the image, not by the file name. JPG, PNG, WEBP and HEIC up to 10 MB.
- EXIF orientation is applied, then the image is rebuilt from pixels, so EXIF, GPS location, XMP and color profiles are all gone. That clean full-size copy is what gets stored.
- The AI gets a separate JPEG copy, at most 2576 px on the long edge.
- Photos are never served from a public URL. They only come through `/api/records/<id>/image/`, which checks the owner. Another user's record returns 404 on every endpoint.
- Deleting a record deletes its photo and thumbnail files.
- SnapSheet never writes names, amounts or keys to its logs. Search terms are stripped from request logs.
- OpenAI requests are sent with `store=false`.

## Project layout

```
backend/
  snapsheet/            settings, urls, log filter
  accounts/             register, login, logout, me, csrf
  records/
    models.py           SheetRecord
    views.py            HTTP only, no business logic
    services/
      sheet_types.py    fields for each sheet type
      math_engine/      one module per sheet type
      extraction/       providers, schema, prompt, fallback
      images.py         validation, orientation, metadata stripping, AI copy
      excel.py          workbooks, formats, formula guard
      samples.py        generated sample photos and data
      workflow.py       create, read, edit, approve, delete
      data.py           data shape, validation, review rules
      search.py         filters and keyword search
    tests/
frontend/src/
  api/                  typed fetch client
  components/           check banner, editor, photo viewer, dialogs
  pages/                scan, review, success, history, account, sign in
scripts/smoke_test.py
```

## API

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/auth/csrf/` | Sets the CSRF cookie |
| POST | `/api/auth/register/` | Create account and sign in |
| POST | `/api/auth/login/` | Sign in |
| POST | `/api/auth/logout/` | Sign out |
| GET | `/api/auth/me/` | Current user or null |
| GET | `/api/sheet-types/` | Field definitions |
| GET | `/api/records/` | List and search (`q`, `sheet_type`, `status`, `date_from`, `date_to`, `page`) |
| POST | `/api/records/` | Upload a photo (`sheet_type`, `image`, `rotation`) |
| POST | `/api/records/sample/` | Create a sample sheet |
| GET | `/api/records/<id>/` | One record |
| PATCH | `/api/records/<id>/` | Update data, options or title. Returns fresh math. |
| DELETE | `/api/records/<id>/` | Delete record and photo |
| POST | `/api/records/<id>/extract/` | Read the photo with AI |
| POST | `/api/records/<id>/manual/` | Switch to hand entry |
| POST | `/api/records/<id>/approve/` | Approve (`acknowledge_issues`, `override_note`) |
| GET | `/api/records/<id>/image/` | Photo (`variant` = full, preview or thumb) |
| GET | `/api/records/<id>/export/` | Excel for one approved record |
| GET | `/api/records/export/` | Excel for the filtered approved records |

Login is limited to 10 per minute, registration to 10 per hour and AI reads to 30 per hour.

## Decisions I made

- **Blank cells from the AI.** The AI returns an empty string for a blank or unreadable cell, and the server stores it as null. The spec asked for null in the AI output, but Claude structured outputs allow at most 16 nullable (union type) fields per request. With a nullable value and note on every cell, the trades sheet would need 27. The prompt still says empty means null and never zero.
- **Image size for Claude.** Claude Sonnet 5.5 reads up to 2576 px on the long edge and up to 4,784 visual tokens (28 x 28 px each). The AI copy fits both limits. A 12 MP portrait photo goes as 1645 x 2193 instead of being resized a second time by the API.
- **"Were tips split by hours?"** Until you answer, the hours check counts as not checked. Answer No and it disappears.
- **Medium-confidence cells** are highlighted but do not block approval. Low-confidence ones do.
- **Totals** compare paper values with paper values. The one exception is the cash count, where the counted total is count x value.
- **A cash count with no denomination lines** can still be checked from the paper counted total, but approval needs at least one row (the spec's rule). Add one line with a count of 1 if the sheet only has a total.
- **Reading runs inside the request.** That is fine for a demo. Worst case is about two minutes when both providers time out. Production would want a task queue.
- **Photos** are stored as JPEG at quality 90. Thumbnails are 480 px. The review preview is made on request.
- **CSRF on login and register too**, not only on signed-in requests, to block login CSRF.

## What was cut

Nothing from the cut list. Batch export, the rotate button and date filters are all in. Renaming a record from the UI was not built (titles are made automatically).

## Status report

**Works and was tested here**

- 97 backend tests pass: every worked example in the spec, rounding and tolerance edges, blank values, ownership (404) on every record endpoint including image and export, approval rules, file deletion, formula injection, upload validation (fake extension, GIF, over 10 MB, EXIF rotation, GPS stripping, HEIC), CSRF, throttling, and provider fallback with mocks.
- Two wire tests run the real installed `anthropic` and `openai` SDKs against a local fake server and check the exact JSON they send (`output_config.format` and `effort`, with no `temperature`, `top_p`, `top_k`, `tool_choice` or `thinking`; strict `json_schema` and `store=false` for OpenAI).
- TypeScript check and production build pass.
- A live smoke test (25 checks) passed through the Vite proxy on localhost and again through the machine's network address, which is the same path a phone on Wi-Fi uses.
- A headless Chrome run clicked through the real UI at 390 px and 1440 px. It covered sign-up, sample, blocked approval, the hours question, applying shares, approval, Excel download, edit after approval, fast typing then reload, delete, failed AI read, hand entry and empty search. Screenshots of Scan, Review and History at both sizes were checked and fixed.

**Not tested**

- Live AI reading. There were no API keys in the build environment, so Claude and OpenAI were never called for real. The request shapes match the current docs and the installed SDKs, but the first real photo is the real test.
- Real phones and Safari. Only headless Chrome with a phone-sized screen and touch.
- A real iPhone HEIC photo. HEIC was tested with files made by `pillow-heif`.
- PostgreSQL or Neon. Everything ran on SQLite. `DATABASE_URL` support and `psycopg` are in place but unused.
- The Mac and Windows setup commands above. They were written carefully but only run on Linux.

**Known limits**

- Two tabs editing the same record: the last save wins.
- In development all requests reach Django from the proxy at 127.0.0.1, so rate limits are shared by every device.
- Amounts are shown with a $ sign. There is no currency setting.
- AI reading can still be wrong. That is why every value is reviewed and low-confidence cells must be checked before approval.
