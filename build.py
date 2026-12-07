#!/usr/bin/env python
"""Vercel build hook: migrate, seed initial data once, and set the staff login."""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "conference_project.settings")


def main():
    import django
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command

    django.setup()

    is_vercel = (
        os.getenv("VERCEL", "").lower() in {"1", "true", "yes"}
        or bool(os.getenv("VERCEL_URL"))
    )

    if is_vercel:
        if not (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")):
            raise RuntimeError(
                "DATABASE_URL must be set on Vercel. Connect Neon/Postgres first."
            )
        if not os.getenv("DJANGO_SECRET_KEY") and not os.getenv("SECRET_KEY"):
            raise RuntimeError("DJANGO_SECRET_KEY must be set on Vercel.")
        if not os.getenv("STAFF_PASSWORD"):
            raise RuntimeError("STAFF_PASSWORD must be set on Vercel.")

    print("Applying database migrations...")
    call_command("migrate", "--noinput", verbosity=1)

    if is_vercel:
        # WhiteNoise serves hashed copies from STATIC_ROOT at runtime, so the
        # manifest has to exist in the deployed bundle.
        print("Collecting static files...")
        call_command("collectstatic", "--noinput", verbosity=0)

    User = get_user_model()
    if User.objects.filter(is_staff=False).exists():
        print("Attendee data already present; skipping initial fixture.")
    else:
        fixture = BASE_DIR / "fixtures" / "initial_production.json"
        if fixture.exists():
            print("Loading initial attendee data...")
            call_command("loaddata", str(fixture), verbosity=1)
        else:
            print("No initial fixture found; skipping.")

    staff_password = os.getenv("STAFF_PASSWORD", "").strip()
    if staff_password:
        username = (os.getenv("STAFF_USERNAME") or "admin").strip() or "admin"
        email = (os.getenv("STAFF_EMAIL") or "").strip()
        staff = User.objects.filter(username=username).first()
        if staff is None:
            staff = User.objects.create_user(
                username=username,
                email=email,
                password=staff_password,
            )
            action = "Created"
        else:
            action = "Updated"
        staff.is_staff = True
        staff.is_superuser = True
        staff.is_active = True
        staff.email = email
        staff.set_password(staff_password)
        staff.save(update_fields=[
            "email", "is_staff", "is_superuser", "is_active", "password"
        ])
        print(f"{action} staff login: {username}")
    else:
        print("STAFF_PASSWORD not set; staff login unchanged.")

    print("Build complete.")


if __name__ == "__main__":
    main()
