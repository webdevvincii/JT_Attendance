# Vercel deployment

Website name: **JesusTouch_YA_2026**
Vercel project name (must be lowercase): `jesustouch_ya_2026`

## 1. Push to GitHub

Initialize and push this folder to a GitHub repository. `.env`, `.venv`,
`db.sqlite3`, `staticfiles/`, and uploaded media are ignored.

## 2. Import into Vercel

1. In Vercel, **Add New → Project** and import the GitHub repo.
2. Set the project name to `jesustouch_ya_2026`.
3. Framework: Django (auto-detected from `manage.py`).
4. Do **not** override the build command. `pyproject.toml` runs `python build.py`.
5. Vercel automatically runs `collectstatic` because `STATIC_ROOT` is configured.

## 3. Environment variables

Add these in the Vercel project settings:

| Variable | Value |
| --- | --- |
| `DJANGO_SECRET_KEY` | A long random secret |
| `DEBUG` | `False` |
| `DATABASE_URL` | Neon/Postgres connection string (added by the Vercel integration) |
| `SITE_URL` | Final HTTPS URL, if you have a custom domain |
| `STAFF_USERNAME` | Staff username, e.g. `admin` |
| `STAFF_PASSWORD` | Staff password (choose a strong one) |
| `USE_S3_STORAGE` | `True` |
| `AWS_ACCESS_KEY_ID` | Object storage access key |
| `AWS_SECRET_ACCESS_KEY` | Object storage secret key |
| `AWS_STORAGE_BUCKET_NAME` | Bucket name |
| `AWS_S3_REGION_NAME` | `auto` for Cloudflare R2, or the AWS region |
| `AWS_S3_ENDPOINT_URL` | S3-compatible endpoint, e.g. R2 endpoint; blank for AWS S3 |
| `AWS_S3_CUSTOM_DOMAIN` | Public custom domain for the bucket; required for R2 public URLs |
| `AWS_DEFAULT_ACL` | Blank for R2/modern S3 |
| `AWS_QUERYSTRING_AUTH` | `False` |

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
