import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.text import slugify

def receipt_upload_path(instance, filename):
    safe_name = filename.replace("/", "_").replace("\\", "_")
    return f"payment_receipts/{instance.day}/{timezone.now():%Y/%m}/{safe_name}"

class ConferenceRegistration(models.Model):
    class Day(models.TextChoices):
        DAY_1 = "day1", "Day 1 — December 8, 2026"
        DAY_2 = "day2", "Day 2 — December 9, 2026"

    class PaymentStatus(models.TextChoices):
        FULL = "fully_paid", "Fully Paid"
        PARTIAL = "not_fully_paid", "Not Fully Paid"

    class PaymentMethod(models.TextChoices):
        GCASH = "gcash", "GCash"
        CASH = "cash", "Cash"

    full_name = models.CharField(max_length=180)
    zone_congregation = models.CharField(max_length=180, verbose_name="Zone / Congregation")
    day = models.CharField(max_length=4, choices=Day.choices)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices)
    payment_method = models.CharField(max_length=10, choices=PaymentMethod.choices)
    receipt = models.FileField(
        upload_to=receipt_upload_path,
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "pdf"])],
        help_text="JPG, PNG, or PDF. Maximum 5 MB."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Conference registration"
        verbose_name_plural = "Conference registrations"
        constraints = [
            models.UniqueConstraint(
                fields=["full_name", "zone_congregation", "day"],
                name="unique_person_zone_per_day",
            )
        ]
        indexes = [models.Index(fields=["day"], name="registration_day_idx")]

    def __str__(self):
        return f"{self.full_name} — {self.get_day_display()}"

    @property
    def requires_receipt(self):
        return self.payment_status == self.PaymentStatus.FULL and self.payment_method == self.PaymentMethod.GCASH


class EventID(models.Model):
    """An attendee badge generated from an uploaded applicant spreadsheet."""

    full_name = models.CharField(max_length=180)
    first_name = models.CharField(max_length=180)
    email = models.EmailField(blank=True)
    source_file = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "Generated event ID"
        verbose_name_plural = "Generated event IDs"

    def __str__(self):
        return f"{self.badge_number} — {self.first_name}"

    @property
    def badge_number(self):
        return f"YA-{self.pk:04d}"


DAY_CHOICES = (
    (1, "Day 1 — December 8, 2026"),
    (2, "Day 2 — December 9, 2026"),
)

VOUCHER_CODE_LENGTH = 6
VOUCHER_CODE_CHARS = "0123456789"


def generate_voucher_code():
    """Return a random 6-digit voucher code (leading zeroes are allowed)."""
    return "".join(
        secrets.choice(VOUCHER_CODE_CHARS) for _ in range(VOUCHER_CODE_LENGTH)
    )


def registration_day_to_int(day):
    """Convert existing 'day1'/'day2' values to 1/2."""
    return {"day1": 1, "day2": 2}.get(day)


def int_to_registration_day(day):
    """Convert 1/2 back to existing 'day1'/'day2' values."""
    return {1: "day1", 2: "day2"}.get(day)


class ConferenceDaySetting(models.Model):
    """Per-day admin controls for registration and attendance."""

    day = models.PositiveSmallIntegerField(choices=DAY_CHOICES, unique=True)
    is_open = models.BooleanField(
        default=True,
        help_text="Allow public registration for this day.",
    )
    attendance_enabled = models.BooleanField(
        default=False,
        help_text="Allow voucher attendance marking for this day.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Conference day setting"
        verbose_name_plural = "Conference day settings"
        ordering = ["day"]

    def __str__(self):
        return (
            f"Day {self.day}: "
            f"registration {'open' if self.is_open else 'closed'}, "
            f"attendance {'enabled' if self.attendance_enabled else 'disabled'}"
        )


class AttendeeProfile(models.Model):
    """Identity details for walk-in / unlisted attendees."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attendee_profile",
    )
    full_name = models.CharField(max_length=180)
    zone_congregation = models.CharField(
        max_length=180,
        verbose_name="Zone / Congregation",
    )
    is_walk_in = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Attendee profile"
        verbose_name_plural = "Attendee profiles"
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} — {self.zone_congregation}"

    @classmethod
    def create_walk_in(
        cls, *, full_name, zone_congregation, username=None, first_name="",
        password="YA2026"
    ):
        """Create a walk-in User (with a usable password) and return its profile."""
        full_name = (full_name or "").strip()
        zone_congregation = (zone_congregation or "").strip()
        if not full_name:
            raise ValidationError("Walk-in attendees must have a name.")
        if not zone_congregation:
            raise ValidationError("Walk-in attendees must have a zone / congregation.")

        User = get_user_model()
        if username is None:
            base = slugify(first_name or full_name).replace("-", "_")[:20] or "attendee"
            while True:
                username = f"{base}_{secrets.token_hex(3)}"
                if not User.objects.filter(username=username).exists():
                    break

        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=first_name or "",
        )
        return cls.objects.create(
            user=user,
            full_name=full_name,
            zone_congregation=zone_congregation,
            is_walk_in=True,
        )


class AttendanceVoucher(models.Model):
    """Single-use 6-digit attendance code for one conference day."""

    code = models.CharField(
        max_length=VOUCHER_CODE_LENGTH,
        unique=True,
        help_text="Exactly 6 digits. Leave blank to auto-generate.",
    )
    day = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    is_used = models.BooleanField(default=False)
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="used_vouchers",
    )
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Attendance voucher"
        verbose_name_plural = "Attendance vouchers"
        ordering = ["day", "code"]
        indexes = [models.Index(fields=["day"])]

    def __str__(self):
        return f"{self.code} — Day {self.day}"

    def clean(self):
        if self.is_used and (not self.used_by or not self.used_at):
            raise ValidationError(
                "A used voucher must have both used_by and used_at set."
            )
        if not self.is_used and (self.used_by or self.used_at):
            raise ValidationError(
                "An unused voucher cannot have used_by or used_at set."
            )

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        else:
            for _ in range(100):
                candidate = generate_voucher_code()
                duplicate = type(self).objects.filter(code=candidate)
                if self.pk:
                    duplicate = duplicate.exclude(pk=self.pk)
                if not duplicate.exists():
                    self.code = candidate
                    break
            else:
                raise ValidationError("Could not generate a unique voucher code.")

        if len(self.code) != VOUCHER_CODE_LENGTH or not self.code.isdigit():
            raise ValidationError("Voucher code must be exactly 6 digits.")

        self.clean()
        super().save(*args, **kwargs)


class AttendanceLog(models.Model):
    """One attendance record per user per day, backed by one voucher."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="attendance_logs",
    )
    day = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    voucher = models.OneToOneField(
        AttendanceVoucher,
        on_delete=models.PROTECT,
        related_name="attendance_log",
    )
    marked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Attendance log"
        verbose_name_plural = "Attendance logs"
        ordering = ["-marked_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "day"],
                name="unique_attendance_per_user_per_day",
            ),
        ]
        indexes = [models.Index(fields=["day"], name="attendance_day_idx")]

    def __str__(self):
        return f"{self.user} — Day {self.day} at {self.marked_at:%Y-%m-%d %H:%M}"

    def clean(self):
        if self.voucher_id and self.voucher.day != self.day:
            raise ValidationError("The voucher day must match the attendance day.")
        if (
            self.voucher_id
            and self.voucher.is_used
            and self.voucher.used_by_id != self.user_id
        ):
            raise ValidationError(
                "This voucher has already been used by another attendee."
            )

    @classmethod
    def mark(cls, *, user, day, code):
        """Atomically redeem a single-use voucher and record one day of attendance.

        The day setting and voucher rows are locked with ``select_for_update``
        inside one transaction. A conditional ``update`` acts as a compare-and-
        swap so two concurrent requests cannot both claim the same voucher, even
        on databases where ``select_for_update`` is a no-op (e.g. SQLite).
        """
        if day not in dict(DAY_CHOICES):
            raise ValidationError("Invalid attendance day. Please choose Day 1 or Day 2.")

        code = (code or "").strip()
        if len(code) != VOUCHER_CODE_LENGTH or not code.isdigit():
            raise ValidationError("Enter a valid 6-digit voucher code.")

        with transaction.atomic():
            setting = ConferenceDaySetting.objects.select_for_update().get(day=day)
            if not setting.attendance_enabled:
                raise ValidationError(
                    f"Attendance for Day {day} is currently closed. "
                    "Please wait for the organizers to open it."
                )

            if cls.objects.filter(user=user, day=day).exists():
                raise ValidationError(
                    f"Your attendance for Day {day} has already been recorded."
                )

            voucher = AttendanceVoucher.objects.select_for_update().get(code=code)
            if voucher.day != day:
                raise ValidationError("This voucher is not valid for the selected day.")

            if voucher.is_used or voucher.used_by_id is not None:
                raise ValidationError(
                    "This voucher has already been used by another attendee."
                )

            # Compare-and-swap: only the request that flips is_used wins.
            claimed = AttendanceVoucher.objects.filter(
                pk=voucher.pk,
                is_used=False,
                used_by__isnull=True,
            ).update(
                is_used=True,
                used_by=user,
                used_at=timezone.now(),
            )
            if not claimed:
                raise ValidationError(
                    "This voucher has already been used by another attendee."
                )

            try:
                # A savepoint keeps the outer transaction usable if the
                # database's unique constraint wins a same-user/day race.
                with transaction.atomic():
                    log = cls.objects.create(user=user, day=day, voucher=voucher)
            except IntegrityError:
                raise ValidationError(
                    f"Your attendance for Day {day} has already been recorded."
                )

            return log
