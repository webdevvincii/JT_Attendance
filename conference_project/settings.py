import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR / ".env.local")

IS_VERCEL = (
    os.getenv("VERCEL", "").lower() in {"1", "true", "yes"}
    or bool(os.getenv("VERCEL_URL"))
)

# Vercel deployments should never run with Django debug mode enabled.
DEBUG = False if IS_VERCEL else os.getenv("DEBUG", "True").lower() == "true"

SECRET_KEY = (
    os.getenv("DJANGO_SECRET_KEY")
    or os.getenv("SECRET_KEY")
    or "django-insecure-local-development-key-change-me"
)
if IS_VERCEL and SECRET_KEY.startswith("django-insecure"):
    raise RuntimeError("Set DJANGO_SECRET_KEY in Vercel before deploying.")


def _env_list(name, default=""):
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


vercel_url = (os.getenv("VERCEL_URL") or "").strip()
if "://" in vercel_url:
    vercel_url = urlparse(vercel_url).netloc or vercel_url

ALLOWED_HOSTS = _env_list(
    "ALLOWED_HOSTS",
    "" if IS_VERCEL else "127.0.0.1,localhost",
)
CSRF_TRUSTED_ORIGINS = _env_list("CSRF_TRUSTED_ORIGINS")

site_url = (os.getenv("SITE_URL") or "").strip().rstrip("/")
if site_url:
    parsed_site = urlparse(site_url)
    site_host = parsed_site.netloc or parsed_site.path
    if site_host:
        ALLOWED_HOSTS.append(site_host)
    CSRF_TRUSTED_ORIGINS.append(site_url)

if IS_VERCEL:
    if vercel_url:
        ALLOWED_HOSTS.append(vercel_url)
        CSRF_TRUSTED_ORIGINS.append(f"https://{vercel_url}")
    # Covers the current deployment, preview deployments, and the stable project URL.
    ALLOWED_HOSTS.append(".vercel.app")
    CSRF_TRUSTED_ORIGINS.append("https://*.vercel.app")

ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS))
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(CSRF_TRUSTED_ORIGINS))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "registrations",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
# WhiteNoise serves collected static files in production; Django's dev server
# handles them locally, which avoids needing collectstatic while developing.
if not DEBUG:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "conference_project.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
# Keep Vercel on the explicit WSGI entrypoint from pyproject.toml.
WSGI_APPLICATION = "conference_project.wsgi.application"

DATABASE_URL = (
    os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or ""
).strip()
if DATABASE_URL.startswith(("postgres://", "postgresql://")):
    parsed = urlparse(DATABASE_URL)
    query = parse_qs(parsed.query)
    options = {}
    if "sslmode" in query:
        options["sslmode"] = query["sslmode"][0]
    elif os.getenv("POSTGRES_SSLMODE", "require").lower() != "none":
        options["sslmode"] = os.getenv("POSTGRES_SSLMODE", "require")
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "localhost",
        "PORT": parsed.port or 5432,
        "OPTIONS": options,
        # Reuse connections between requests so bursts of check-ins do not pay
        # a TLS handshake for every write. Set DB_CONN_MAX_AGE=0 on serverless
        # hosts if the database has a low connection limit.
        "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
    }}
elif IS_VERCEL:
    raise RuntimeError("Set DATABASE_URL to a PostgreSQL connection string on Vercel.")
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        # Wait instead of failing with "database is locked" when several
        # staff/attendees write at the same time. WAL mode is enabled in
        # registrations/apps.py.
        "OPTIONS": {"timeout": 20},
    }}

# Process-local cache used for small, frequently rebuilt data (certificate and
# badge renders, dashboard counters). LocMem is per-process, so nothing
# important is stored here.
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "jesustouch-ya-cache",
    "TIMEOUT": 600,
    "OPTIONS": {"MAX_ENTRIES": 2000},
}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
# Hashed/manifest static files are for production (after collectstatic).
# Plain storage keeps `runserver` and the test runner working without a build step.
STATICFILES_STORAGE = (
    "whitenoise.storage.CompressedManifestStaticFilesStorage"
    if not DEBUG
    else "django.contrib.staticfiles.storage.StaticFilesStorage"
)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": STATICFILES_STORAGE},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# External uploads are required on Vercel because its filesystem is ephemeral.
# Works with AWS S3, Cloudflare R2, and other S3-compatible providers.
USE_S3_STORAGE = (
    os.getenv("USE_S3_STORAGE", "").lower() in {"1", "true", "yes"}
    or bool(os.getenv("AWS_STORAGE_BUCKET_NAME"))
)
if USE_S3_STORAGE:
    AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "")
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")
    AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME", "")
    AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "auto")
    AWS_S3_ENDPOINT_URL = os.getenv("AWS_S3_ENDPOINT_URL") or None
    AWS_S3_CUSTOM_DOMAIN = os.getenv("AWS_S3_CUSTOM_DOMAIN") or None
    if AWS_S3_CUSTOM_DOMAIN and "://" in AWS_S3_CUSTOM_DOMAIN:
        parsed_domain = urlparse(AWS_S3_CUSTOM_DOMAIN)
        AWS_S3_CUSTOM_DOMAIN = f"{parsed_domain.netloc}{parsed_domain.path}".rstrip("/")
    AWS_QUERYSTRING_AUTH = (
        os.getenv("AWS_QUERYSTRING_AUTH", "False").lower() == "true"
    )
    AWS_DEFAULT_ACL = os.getenv("AWS_DEFAULT_ACL") or None
    AWS_S3_SIGNATURE_VERSION = os.getenv("AWS_S3_SIGNATURE_VERSION", "s3v4")
    AWS_S3_URL_PROTOCOL = os.getenv("AWS_S3_URL_PROTOCOL", "https:")
    # Supabase Storage requires path-style addressing with its S3 endpoint.
    AWS_S3_ADDRESSING_STYLE = os.getenv("AWS_S3_ADDRESSING_STYLE") or (
        "path"
        if AWS_S3_ENDPOINT_URL and "supabase.co" in AWS_S3_ENDPOINT_URL
        else None
    )
    AWS_S3_OBJECT_PARAMETERS = {"CacheControl": "max-age=86400"}
    STORAGES["default"] = {"BACKEND": "storages.backends.s3.S3Storage"}
    if IS_VERCEL and not AWS_STORAGE_BUCKET_NAME:
        raise RuntimeError("Set AWS_STORAGE_BUCKET_NAME for Vercel uploads.")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "admin_login"
LOGIN_REDIRECT_URL = "admin_dashboard"
LOGOUT_REDIRECT_URL = "home"

# Upload and production security defaults.
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

if IS_VERCEL:
    # Vercel terminates TLS and forwards the original scheme in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
elif os.getenv("USE_X_FORWARDED_PROTO", "False").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Enable only once you are certain the whole site should be HTTPS-only.
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("SECURE_HSTS_INCLUDE_SUBDOMAINS", "False").lower() == "true"
SECURE_HSTS_PRELOAD = os.getenv("SECURE_HSTS_PRELOAD", "False").lower() == "true"

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
