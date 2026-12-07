from django.apps import AppConfig
from django.db.backends.signals import connection_created


def _prepare_sqlite(sender, connection, **kwargs):
    """Make SQLite friendlier to many simultaneous readers and writers.

    WAL lets reads continue while a write is in progress, and the busy timeout
    waits for the short write lock instead of raising "database is locked".
    These settings only apply to the local SQLite database; PostgreSQL ignores
    them.
    """
    if connection.vendor != "sqlite":
        return
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=20000;")
        cursor.execute("PRAGMA foreign_keys=ON;")


class RegistrationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "registrations"

    def ready(self):
        connection_created.connect(
            _prepare_sqlite,
            dispatch_uid="registrations.prepare_sqlite",
        )
