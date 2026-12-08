# AGENTS.md

Django 5/6 app for JESUS TOUCH YA conference registration, vouchers, attendance, ID badges, and certificates.
One Django project (`conference_project`) with one app (`registrations`). No npm step at runtime.

## Commands (Windows PowerShell, Python 3.12)

```powershell
.\.venv\Scripts\python.exe manage.py runserver
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test registrations
```

- Full suite is 101 tests and takes ~2-3 minutes; that is normal.
- Run one test class/method: `.\.venv\Scripts\python.exe manage.py test registrations.tests.EventIDTests.test_upload_extracts_first_names_and_serves_badges`.
- No linter or CI is configured. Python code follows Black formatting (VS Code formats on save).
- Create a staff login with `createsuperuser`; staff pages require `is_staff=True`.

## Layout

- All routes: `conference_project/urls.py`. All views: `registrations/views.py` (function-based).
- Models, forms, admin, badge/certificate/voucher rendering: `registrations/models.py`, `forms.py`, `admin.py`, `id_cards.py`, `certificates.py`, `vouchers.py`.
- Templates: project-level `templates/registrations/`. Static assets: `static/`.
- Server-rendered Django templates plus vanilla JS. Tailwind utilities are compiled into `static/css/tailwind.css` (`tailwind.config.js` + `tailwind.input.css`); `templates/base.html` must not load the Tailwind CDN. `static/css/site.css` holds custom rules and print styles.

## Domain quirks

- Two different day encodings: `ConferenceRegistration.day` uses strings `"day1"`/`"day2"`; attendance models (`ConferenceDaySetting`, `AttendanceVoucher`, `AttendanceLog`) use integers `1`/`2`. Conversion helpers live in `models.py`.
- Two auth flows: staff pages use `staff_required` via `@user_passes_test`; attendee login (`user_login`) accepts any Django user and matches username case-insensitively (password stays `YA2026`). `LOGIN_URL` points to the staff login.
- The shared attendee password `YA2026` is hardcoded as `ACCOUNT_PASSWORD` in `views.py`, not an environment variable. Spreadsheet import, walk-in registration, account creation, and password reset all use it.
- Spreadsheet imports share `read_attendees()` + `_sync_attendee_users()`. `/staff/ids/` deletes all `EventID` rows then recreates them and syncs accounts; `/staff/accounts/` (`action=import`) syncs accounts only. Account matching is by (email, full name) so relatives sharing one Gmail get separate accounts; a single-email row matching one existing account is reused (spelling fixes update it); rows with no email match by full name. Staff accounts are skipped and never deleted.
- Name parsing (`id_cards.extract_first_name` / `read_attendees`) handles `Last, First`, `First Last, Jr.`, titles like `Ps.`, ALL-CAPS/lowercase normalization, and split First/Last name columns. Badge/account first names come from this logic.
- `AttendanceLog.mark()` is intentionally atomic: `transaction.atomic()` + `select_for_update()` + conditional `update(is_used=False, used_by__isnull=True)` compare-and-swap. Preserve this when changing attendance logic.
- `ConferenceDaySetting` rows are seeded by migration `0004_attendance_flow`; `_get_day_settings()` also creates missing rows. Tests assume both day rows exist.
- Badge output is tied to `static/images/id.jpg` dimensions and the `NAME_BOX` constants in `id_cards.py`; fonts are bundled in `static/fonts/`. Tests assert that only the name band changes, so changing the template image requires updating those constants/tests.
- Completion certificates are staff-only (`/staff/certificates/`). Eligibility means non-staff users with `AttendanceLog` rows for both days. Staff can also generate a certificate for any typed name at `/staff/certificates/manual/` (no account or attendance needed, nothing stored). Rendering lives in `registrations/certificates.py` and uses `static/images/certificate.jpg` plus its own `NAME_BOX`; certificates are generated on demand, not stored.

## Performance rules

- After adding Tailwind classes to templates, rebuild `static/css/tailwind.css` and commit it: `tailwindcss.exe -c tailwind.config.js -i tailwind.input.css -o static/css/tailwind.css --minify`. There is no runtime compiler, so a missing class silently renders unstyled.
- Generated images (badge PNG, badge thumbnail, certificate PNG/JPEG/PDF) go through `_cached_bytes_response()` in `views.py`, which sets an `ETag` and `Cache-Control: private, no-cache`. The ETag keys come from `badge_cache_key()` / `certificate_cache_key()` / `voucher_sheet_cache_key()`; if you start depending on another input (font, layout constant), add it to those keys or browsers will keep stale bytes.
- `id_cards.py` and `certificates.py` cache the decoded template image and fonts per process, keyed by file mtime. Draw on `.copy()`; never mutate the cached image.
- Keep `optimize=True` out of per-request PNG saves (it is ~4x slower); only the ZIP bulk download uses it.
- `admin_dashboard` must stay aggregate-only (`_attendance_counts()`); do not reintroduce per-day row loading.
- SQLite gets WAL + `busy_timeout` from `registrations/apps.py`; keep the compare-and-swap in `AttendanceLog.mark()` intact. Production concurrency depends on `DATABASE_URL` (PostgreSQL); `DB_CONN_MAX_AGE` defaults to 60 and can be set to 0 for serverless/pooled databases.

## Data, env, deployments

- Local database is SQLite (`db.sqlite3`, gitignored). PostgreSQL is used only when `DATABASE_URL` is set.
- Settings load `.env` and then `.env.local`; because `python-dotenv` does not override existing values, `.env` wins for duplicate keys. Never commit `.env*`.
- `build.py` is the Vercel build hook only. It runs migrations, loads `fixtures/initial_production.json` when no non-staff users exist, and creates/updates the staff account from `STAFF_PASSWORD`. Do not run it as normal local setup.
- `fixtures/initial_production.json` contains real attendee accounts; treat it as production data.
- Vercel build settings live in `[tool.vercel]` in `pyproject.toml`; `vercel.json` only pins the schema. Production uploads require S3-compatible storage because Vercel's filesystem is ephemeral.

## Docs

- Trust `conference_project/urls.py` and tests over prose. The README URL table is current.
- `USER_GUIDE.md` staff links use `/staff/attendees/1/` and `/staff/export/1/`, but the code only accepts `day1`/`day2`; integer paths redirect to the dashboard.
