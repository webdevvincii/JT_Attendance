# Young Adults Conference — Web Attendance & Registration System

A responsive Django web application for the **JESUS TOUCH** conference
**“Blessed to Be a Blessing”** — Young Adults & Young Professionals Gathering.

| Detail | Value |
| --- | --- |
| Event | Blessed to Be a Blessing |
| Organization | JESUS TOUCH |
| Date | December 8–9, 2026 |
| Time | 8:00 AM – 11:00 AM |
| Venue | Fersal Hotel, Puerto Princesa City |

Participants register **separately for Day 1 and Day 2**. Staff members use a
secure dashboard to review registrations, filter attendees, open uploaded
GCash receipts, and export CSV reports.

## Features

- Two independent registration forms (`/register/day-1/` and `/register/day-2/`)
- Payment status (Fully Paid / Not Fully Paid) and payment method (GCash / Cash)
- GCash receipt upload (JPG, PNG, PDF; max 5 MB) required only for fully paid GCash registrations
- Duplicate protection: one registration per name + zone + day
- Staff login restricted to accounts with `is_staff=True`
- Admin dashboard with live counts and recent registrations
- Per-day attendee lists with search, zone filter, and payment filter
- CSV export per day (UTF-8 with BOM, Excel-friendly)
- Django admin for full record management
- Responsive Tailwind CSS interface with a custom CSS fallback and vanilla JavaScript
- SQLite for local development; PostgreSQL via `DATABASE_URL` for production
- Event ID generator: upload an applicant Excel/CSV file with full names and Gmail/email addresses, create or update attendee accounts with password `YA2026`, then print badges or download PNGs
- Per-day attendance controls: independently open/close Day 1 and Day 2 attendance
- Single-use 6-digit attendance vouchers with printable A4/Letter cut-sheets and PDF downloads
- Staff-only completion certificates for attendees who finish both Day 1 and Day 2, plus manual certificates for any typed name, with PNG/PDF downloads and A4 landscape printing
- Environment-based secrets and security settings

## Requirements

- Python 3.10+ (Python 3.12 recommended; tested on Windows 11)
- pip
- Optional: PostgreSQL 14+ for production deployment

## Quick start (Windows PowerShell)

```powershell
# 1. From the project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 3. Create your local environment file and edit the secret key
Copy-Item .env.example .env
notepad .env

# 4. Create the SQLite database and apply migrations
python manage.py migrate

# 5. Create an administrator (staff) account
python manage.py createsuperuser

# 6. Run the development server
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in your browser.

> If PowerShell blocks virtual-environment activation, run
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

### macOS / Linux equivalent

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## VS Code setup

The repository includes a `.vscode/` folder with the Python interpreter path,
format-on-save, Django template associations, and recommended extensions.

1. Open the project folder in VS Code.
2. Select the interpreter from `.venv` (**Ctrl+Shift+P → Python: Select Interpreter**).
3. The included `.vscode/launch.json` provides a **Django: runserver** debug configuration.
4. Install the recommended extensions when VS Code prompts you.

## Environment variables

Settings are read from `.env` in the project root by `python-dotenv`.
See `.env.example` for a copyable template.

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Django signing key | Insecure development key |
| `DEBUG` | `True` for development only | `True` |
| `ALLOWED_HOSTS` | Comma-separated hostnames | `127.0.0.1,localhost` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins for CSRF | empty |
| `DATABASE_URL` | PostgreSQL URL; blank uses SQLite | blank |
| `POSTGRES_SSLMODE` | SSL mode when `DATABASE_URL` has no `sslmode` | `require` |
| `USE_X_FORWARDED_PROTO` | Trust `X-Forwarded-Proto` from a reverse proxy | `False` |
| `SECURE_HSTS_SECONDS` | HSTS max age; enable only for an HTTPS-only site | `0` |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | Include subdomains in HSTS | `False` |
| `SECURE_HSTS_PRELOAD` | Allow HSTS preload | `False` |

PostgreSQL URL format:

```
postgresql://USER:PASSWORD@HOST:PORT/DATABASE_NAME?sslmode=require
```

`psycopg[binary]` is included in `requirements.txt` for PostgreSQL support.

## Main URLs

| Path | Description |
| --- | --- |
| `/` | Public conference landing page |
| `/register/day-1/` | Day 1 registration form (Dec 8) |
| `/register/day-2/` | Day 2 registration form (Dec 9) |
| `/registration/success/` | Confirmation after a successful submission |
| `/register/walk-in/` | Create an account for attendees not in the uploaded sheet |
| `/login/` | Attendee sign-in (first name + `YA2026`) |
| `/dashboard/` | Attendee dashboard with Day 1/Day 2 attendance buttons |
| `/logout/` | Attendee sign-out |
| `/staff/login/` | Staff sign-in |
| `/staff/dashboard/` | Protected staff dashboard |
| `/staff/attendees/day1/` | Day 1 attendee list and filters |
| `/staff/attendees/day2/` | Day 2 attendee list and filters |
| `/staff/export/day1/` | Day 1 CSV export |
| `/staff/export/day2/` | Day 2 CSV export |
| `/staff/certificates/` | Staff-only completion certificate list |
| `/staff/certificates/manual/` | Create a certificate for a manually typed name (`?full_name=...`) |
| `/staff/certificates/manual/png/` | Preview/download a manual certificate as PNG (`?full_name=...`) |
| `/staff/certificates/manual/pdf/` | Download a manual certificate as PDF (`?full_name=...`) |
| `/staff/certificates/print/` | Printable A4 landscape certificate sheet (`?user=<id>` for one attendee) |
| `/staff/certificates/<id>/png/` | Download one attendee certificate as PNG |
| `/staff/certificates/<id>/image/` | Print-quality JPEG used by the print sheet |
| `/staff/certificates/<id>/pdf/` | Download one attendee certificate as PDF |
| `/staff/ids/` | Upload applicant spreadsheet to generate event IDs |
| `/staff/ids/preview/` | Preview, print, and download generated badges |
| `/staff/ids/print/` | Printable A4 badge sheet |
| `/staff/ids/<id>/png/` | Full-size badge PNG (print/download) |
| `/staff/ids/<id>/thumb/` | Small JPEG preview used by the badge grid |
| `/staff/ids/download/` | ZIP download of all badge PNGs |
| `/staff/ids/clear/` | Clear all generated IDs (POST) |
| `/staff/days/` | Open/close Day 1 and Day 2 registration and attendance |
| `/staff/days/1/vouchers/` | Day 1 voucher manager |
| `/staff/days/2/vouchers/` | Day 2 voucher manager |
| `/staff/days/1/vouchers/generate/` | Generate 100 Day 1 codes (POST) |
| `/staff/days/2/vouchers/generate/` | Generate 100 Day 2 codes (POST) |
| `/staff/days/1/vouchers/print/` | Printable Day 1 voucher sheet (`?paper=letter`) |
| `/staff/days/2/vouchers/print/` | Printable Day 2 voucher sheet (`?paper=letter`) |
| `/staff/days/1/vouchers/pdf/` | Download Day 1 voucher cut-sheet as PDF (`?paper=letter`) |
| `/staff/days/2/vouchers/pdf/` | Download Day 2 voucher cut-sheet as PDF (`?paper=letter`) |
| `/attendance/login/` | Attendee sign-in for voucher redemption |
| `/attendance/1/` | Day 1 attendance check-in |
| `/attendance/2/` | Day 2 attendance check-in |
| `/django-admin/` | Full Django admin (superuser/staff) |

Only users with `is_staff=True` can access the staff pages. Use
`python manage.py createsuperuser` to create the first administrator; grant
staff access to additional users from `/django-admin/`.

## Event ID generator

From the dashboard, open **Generate Event IDs** and upload an `.xlsx`, `.xlsm`,
or `.csv` applicant file (max 5 MB).

- The full-name column is auto-detected (`Full Name`, `Name`, `Applicant`, etc.);
  if no header matches, column A is used.
- The Gmail/email column is auto-detected (`Gmail`, `Email`, `Email Address`,
  etc.). Missing email cells are allowed but leave the account email blank.
- Only the **first name** is placed on the badge. Both `First Last` and
  `Last, First` formats are handled.
- For every row, a Django `User` is created or updated. The first name becomes
  the username for new accounts (sanitized, lowercase), and all matched accounts
  get `first_name`, `email`, and the password `YA2026` via `set_password()`.
- Duplicate first names receive a numeric suffix only when necessary:
  `juan`, `juan2`, `juan3`. A unique name such as `maria` is left unsuffixed.
- Existing users are matched by email (case-insensitively) and keep their
  existing username. Staff accounts are never modified.
- Each upload **replaces** previously generated IDs, but never deletes users.
- Badges are numbered `YA-0001`, `YA-0002`, and so on.
- The preview page offers an A4 print sheet, a ZIP of all PNG files, and a
  PNG download for each badge. PNG badges are 1200 × 800 px.
- Badges use `static/images/id.jpg` (the renamed uploaded ID template)
  as-is, with no tint or extra text. Only the capitalized first name (`Aa`
  format) is drawn into the blank **Name** placeholder.
- A **Clear generated IDs** button on the generator/preview pages deletes all
  generated IDs.

Generated IDs are stored in the `EventID` table and can also be managed from
Django admin.

## Day controls and attendance vouchers

From the dashboard, open **Manage Day 1 & Day 2** (`/staff/days/`) to:

- Toggle **registration open/close** and **attendance enabled/disabled** for each
  day independently. An attendee cannot redeem a Day 2 voucher while Day 2
  attendance is disabled; the check is enforced in `AttendanceLog.mark()` and
  again in the check-in view.
- Open a day's voucher manager and use **Generate 100 codes**. Each click adds
  100 new globally unique 6-digit codes for that day; existing and used codes
  are never removed.
- Open the **printable sheet** to get 100 small cuttable slips on one A4 or US
  Letter page (20 rows × 5 columns). Add `?paper=letter` to switch paper size.
  Codes beyond 100 continue on additional pages.
- Use **Download PDF** to save the same cut-sheet as a PDF (A4 by default,
  `?paper=letter` for Letter) without going through the browser print dialog.
- See how many vouchers were generated and redeemed; used codes show the
  redeemed user and timestamp.
- The staff dashboard also shows **Day 1 Attendance** and **Day 2 Attendance**
  counts plus per-day attendee lists with username/first name, full name,
  zone/congregation, voucher code used, and timestamp. Uploaded spreadsheets can
  include a **Zone / Congregation** column; it is stored on the user's
  `AttendeeProfile` so the same details appear for uploaded and walk-in attendees.

Attendees sign in at `/login/` (username is the first name from the uploaded
sheet, password `YA2026`) and are redirected to `/dashboard/`. The dashboard
shows a **Click this for Day 1 Attendance** / **Click this for Day 2 Attendance**
button only for days the admin has enabled and that the attendee has not yet
completed. Clicking a button opens a modal where the attendee enters the unique
6-digit voucher code; successful or failed attempts are confirmed back on the
dashboard. `/attendance/login/` remains as a backward-compatible login alias and
`/attendance/1/`, `/attendance/2/` remain as direct (non-modal) check-in URLs.
Authenticated users are redirected away from the public registration forms.

Redemption is atomic: the day setting and voucher are locked with
`select_for_update()` inside `transaction.atomic()`, then a conditional
`update(is_used=False, used_by__isnull=True)` works as a compare-and-swap so two
users cannot claim the same voucher at the same time. The voucher must match the
selected day and must be unused, and each user can have only one attendance
record per day (database `UniqueConstraint`, caught and reported as a friendly
error). Closed days, invalid days, used vouchers, wrong-day codes, unknown
codes, malformed codes, and already-recorded days all return clear messages on
the attendee dashboard.

The new tables are `ConferenceDaySetting`, `AttendanceVoucher`, `AttendanceLog`,
and `AttendeeProfile`. Migration `0004_attendance_flow` seeds the two day-setting
rows with registration open and attendance disabled.

## Completion certificates

Only staff members can generate certificates. Open **Completion Certificates**
from the staff dashboard (`/staff/certificates/`) to see attendees who have
attendance records for **both Day 1 and Day 2**. The same link is available in
the staff header and on the Django admin index. Attendees without both days do
not appear and their certificate endpoints return 404.

- Certificates use `static/images/certificate.jpg` and draw the attendee's full
  name in the blank band above the centre rule. The name comes from
  `AttendeeProfile.full_name` and falls back to the Django user's name or
  username.
- Each attendee can be previewed or downloaded as a PNG, downloaded as an A4
  landscape PDF, or opened in the print view.
- **Add a certificate by name** on the certificate list opens
  `/staff/certificates/manual/`. Type any full name to preview it and download
  PNG/PDF files without creating an account or recording attendance. Manually
  typed names are normalized like imported names (ALL-CAPS becomes title case;
  mixed case such as "McDonald" is kept).
- **Print all certificates** opens `/staff/certificates/print/`, which prints
  one certificate per A4 landscape page. Add `?user=<id>` to print only one.
- Certificates are rendered on demand; no certificate files or database rows are
  stored. This keeps the feature working on Vercel's ephemeral filesystem.

## Walk-in / unlisted attendees

Use the **Create your account here** link on the home page, or open
`/register/walk-in/`. The form asks only for **Name** and **Zone / Congregation**.

- The first name from **Name** becomes the username (sanitized and suffixed only
  when that username is already taken).
- A Django `User` is created with `first_name`, password `YA2026`, and a matching
  `AttendeeProfile` storing the full name, zone, and `is_walk_in=True`.
- The attendee is redirected to `/login/` with a message showing the username
  and reminding them of the password `YA2026`.
- Submitting the same name and zone again reuses the existing account and shows
  its username instead of crashing.
- After signing in, walk-ins use the same dashboard and 6-digit voucher flow as
  uploaded attendees.

## Database and migrations

```powershell
python manage.py makemigrations
python manage.py migrate
python manage.py makemigrations --check --dry-run   # verify no pending changes
python manage.py test
```

The initial migration `registrations/migrations/0001_initial.py` creates the
`ConferenceRegistration` model. SQLite data lives in `db.sqlite3` (ignored by
Git). Uploaded receipts are stored under `media/payment_receipts/<day>/<year>/<month>/`.

## Static and media files

- `static/css/tailwind.css` — compiled Tailwind utilities (no CDN, no npm at runtime)
- `tailwind.config.js` and `tailwind.input.css` — sources for the Tailwind build
- `static/css/site.css` — custom styling, print rules, and offline fallbacks
- `static/js/main.js` — shows/hides the receipt field based on payment selection
- `static/images/logo-circle.png` — circular JESUS TOUCH logo used in the site header and dashboard
- `static/images/logo.png` — original square 512 px logo asset
- `static/images/favicon.png` — circular browser tab icon generated from the logo
- `static/images/ya-image.jpg` — conference theme image on the landing page and dashboard
- `static/images/btb.jpg` — "Blessed to be a Blessing" banner on the attendee dashboard
- `static/images/id.jpg` — ID badge template used by the event ID generator
- `static/images/certificate.jpg` — A4 landscape completion certificate template
- `static/images/conference-poster.svg` — editable conference poster
- `media/` — user-uploaded receipts (served by Django only when `DEBUG=True`)

In production, run `python manage.py collectstatic` so WhiteNoise can serve
`static/` and configure your web server or object storage for `media/`. The
Vercel build hook (`build.py`) already runs `collectstatic`.

### Rebuilding the Tailwind stylesheet

Tailwind utilities are compiled ahead of time into `static/css/tailwind.css`
instead of loading `cdn.tailwindcss.com` in the browser. After adding or
changing utility classes in `templates/`, rebuild the file (no Node install is
needed; use `npx tailwindcss` instead of the standalone binary if you prefer):

```powershell
# Standalone CLI, v3.4.x, downloaded from tailwindlabs/tailwindcss releases
tailwindcss.exe -c tailwind.config.js -i tailwind.input.css -o static/css/tailwind.css --minify
```

Commit the regenerated `static/css/tailwind.css`; the site never compiles CSS
at runtime.

## Performance

- **No Tailwind CDN.** The compiled stylesheet is ~16 KB instead of a ~100 KB
  JavaScript compiler that rebuilds styles in every browser on every page load.
- **Small images.** `btb.png` (1.27 MB) became `btb.jpg` (~150 KB) and the header
  logo is stored at 128×128 (~10 KB) instead of 512×512 (~70 KB).
- **Cached generated images.** Badges and certificates are rendered on demand
  and served with an `ETag` plus `Cache-Control: private, no-cache`. A repeat
  view answers a small `304 Not Modified` instead of re-rendering the artwork.
- **Decoded artwork and fonts are reused** between requests (`registrations/
  id_cards.py`, `registrations/certificates.py`), and PNGs use
  `compress_level=6` instead of the far slower `optimize=True`.
- **Fewer queries.** The staff dashboard counts check-ins with one aggregate
  query instead of loading both attendance lists, and the badge grid loads
  480 px JPEG thumbnails instead of full 1200×800 PNGs.
- **SQLite WAL mode** is enabled per connection, so reads do not block during a
  check-in and concurrent writers wait instead of failing with
  `database is locked`.
- **GZip** middleware compresses HTML responses.


## Production notes

1. Set `DEBUG=False`, a strong `SECRET_KEY`, and your real `ALLOWED_HOSTS`.
2. Set `CSRF_TRUSTED_ORIGINS` to your HTTPS origin(s).
3. Provide a PostgreSQL `DATABASE_URL` and run migrations.
4. Run `python manage.py collectstatic --noinput`.
5. Serve with Gunicorn, for example:

   ```bash
   gunicorn conference_project.wsgi:application --bind 0.0.0.0:8000
   ```

6. Terminate TLS at your reverse proxy/load balancer. `SECURE_SSL_REDIRECT`,
   secure cookies, and `X_FRAME_OPTIONS=DENY` are enabled automatically when
   `DEBUG=False`.
7. Back up the database and the `media/` directory regularly.

## Project structure

```
.
├── conference_project/       # Django project settings and URLs
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── registrations/            # Main Django app
│   ├── migrations/
│   │   ├── __init__.py
│   │   └── 0001_initial.py
│   ├── __init__.py
│   ├── admin.py
│   ├── apps.py
│   ├── certificates.py
│   ├── forms.py
│   ├── id_cards.py
│   ├── models.py
│   ├── tests.py
│   └── views.py
├── templates/                # Project-level templates
│   ├── base.html
│   └── registrations/
├── static/
│   ├── css/
│   ├── images/
│   └── js/
├── media/
├── .env.example
├── .gitignore
├── manage.py
├── README.md
└── requirements.txt
```

## Troubleshooting

- **`ModuleNotFoundError: No module named 'dotenv'`** — activate the virtual environment and reinstall `requirements.txt`.
- **`OperationalError: no such table`** — run `python manage.py migrate`.
- **Cannot log in to `/staff/dashboard/`** — your account needs `is_staff=True`; use a superuser created with `createsuperuser`.
- **Uploaded receipt link does not open** — `DEBUG=True` is required for Django to serve media files locally; production must serve `media/` through the web server.
