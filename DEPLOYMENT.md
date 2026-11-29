# Vercel deployment

Website name: **JesusTouch_YA_2026**
Live URL: https://jesustouch-ya2026.vercel.app
Vercel project name (must be lowercase): `jesustouch-ya2026`

## 1. Push to GitHub

The repository is connected to:

```text
https://github.com/webdevvincii/JT_Attendance.git
```

`.env`, `.env.local`, `.venv`, `db.sqlite3`, `staticfiles/`, and uploaded media
are ignored.

## 2. Import into Vercel

1. In Vercel, **Add New → Project** and import `JT_Attendance`.
2. Set the project name to `jesustouch-ya2026`.
3. Framework: Django (auto-detected from `manage.py`).
4. Do **not** override the build command. `pyproject.toml` runs `python build.py`.
5. Vercel automatically runs `collectstatic` because `STATIC_ROOT` is configured.

## 3. Environment variables

Add these in the Vercel project settings:

| Variable | Value |
| --- | --- |
| `DJANGO_SECRET_KEY` | A long random secret |
| `DEBUG` | `False` |
| `DATABASE_URL` | Supabase/Postgres connection string |
| `SITE_URL` | Final HTTPS URL, if you have a custom domain |
| `STAFF_USERNAME` | Staff username, e.g. `admin` |
| `STAFF_PASSWORD` | Staff password (choose a strong one) |
| `USE_S3_STORAGE` | `True` |
| `AWS_ACCESS_KEY_ID` | Supabase Storage S3 access key |
| `AWS_SECRET_ACCESS_KEY` | Supabase Storage S3 secret key |
| `AWS_STORAGE_BUCKET_NAME` | Supabase Storage bucket name |
| `AWS_S3_REGION_NAME` | Region from Supabase **Storage → S3 Configuration** |
| `AWS_S3_ENDPOINT_URL` | `https://PROJECT_REF.storage.supabase.co/storage/v1/s3` |
| `AWS_S3_CUSTOM_DOMAIN` | `PROJECT_REF.supabase.co/storage/v1/object/public/BUCKET` |
| `AWS_DEFAULT_ACL` | Leave blank |
| `AWS_QUERYSTRING_AUTH` | `False` |

`DATABASE_URL` format:

```text
postgresql://USER:PASSWORD@HOST:5432/postgres?sslmode=require
```

URL-encode special characters in the password: `@` → `%40`, `$` → `%24`,
`&` → `%26`, `#` → `%23`, `/` → `%2F`.

`build.py` migrates the database, loads `fixtures/initial_production.json` once
when no attendee accounts exist, and creates/updates the staff login from
`STAFF_USERNAME` / `STAFF_PASSWORD`.

## 4. Deploy and verify

After the first deploy, check:

- `/` — home page
- `/staff/login/` — staff-only login
- `/login/` — attendee login
- `/dashboard/` — attendee dashboard and banner
- `/staff/dashboard/` — Day 1 / Day 2 counts and Account Management
- `/staff/days/1/vouchers/` — voucher manager

Attendee accounts from the local database are included in the initial fixture.
The staff account is **not** included; it comes from the environment variables.
