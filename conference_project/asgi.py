"""ASGI entry point for the conference registration application."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "conference_project.settings")

application = get_asgi_application()
