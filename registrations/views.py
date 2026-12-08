import csv
import hashlib
import io
import zipfile

from collections import Counter

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError, Q
from django.http import HttpResponse, HttpResponseNotModified
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .certificates import (
    certificate_cache_key,
    certificate_display_name,
    certificate_name_for_manual,
    manual_certificate_cache_key,
    render_certificate_jpeg,
    render_certificate_pdf,
    render_certificate_png,
    render_name_pdf,
    render_name_png,
)
from .forms import (
    AccountCreateForm,
    AccountEditForm,
    IDBadgeForm,
    IDUploadForm,
    ManualCertificateForm,
    RegistrationForm,
    WalkInRegistrationForm,
)
from .id_cards import (
    badge_cache_key,
    extract_first_name,
    read_attendees,
    render_badge,
    render_badge_thumbnail,
)
from .models import (
    AttendanceLog,
    AttendanceVoucher,
    AttendeeProfile,
    ConferenceDaySetting,
    ConferenceRegistration,
    EventID,
    generate_voucher_code,
)
from .vouchers import render_voucher_sheet_pdf, voucher_sheet_cache_key

DAY_LABELS = {"day1": "Day 1", "day2": "Day 2"}
DAY_DATES = {"day1": "December 8, 2026", "day2": "December 9, 2026"}
ATTENDANCE_DAY_BY_SLUG = {"day1": 1, "day2": 2}
ACCOUNT_PASSWORD = "YA2026"
ATTENDANCE_DAY_LABELS = {
    1: "Day 1 — December 8, 2026",
    2: "Day 2 — December 9, 2026",
}


def _get_day_settings():
    """Return the Day 1 and Day 2 setting rows, creating them if missing."""
    settings = ConferenceDaySetting.objects.in_bulk((1, 2), field_name="day")
    for day in (1, 2):
        if day not in settings:
            settings[day], _ = ConferenceDaySetting.objects.get_or_create(day=day)
    return settings


def _attendance_rows(day):
    """Return staff-friendly check-in rows for one conference day.

    ``values()`` reads only the columns the table needs instead of building an
    ``AttendanceLog`` and ``User`` model instance per check-in.
    """
    logs = (
        AttendanceLog.objects.filter(day=day)
        .values(
            "user__username",
            "user__first_name",
            "user__last_name",
            "user__attendee_profile__full_name",
            "user__attendee_profile__zone_congregation",
            "voucher__code",
            "marked_at",
        )
        .order_by("-marked_at")
    )
    rows = []
    for log in logs:
        first_name = log["user__first_name"] or ""
        last_name = log["user__last_name"] or ""
        rows.append({
            "username": log["user__username"],
            "first_name": first_name or log["user__username"],
            "full_name": (
                log["user__attendee_profile__full_name"]
                or f"{first_name} {last_name}".strip()
                or first_name
                or log["user__username"]
            ),
            "zone": log["user__attendee_profile__zone_congregation"] or "—",
            "voucher": log["voucher__code"],
            "marked_at": log["marked_at"],
        })
    return rows


def _attendance_counts():
    """Return {day: check-in count} for both conference days in one query."""
    counts = dict(
        AttendanceLog.objects.order_by()
        .values_list("day")
        .annotate(total=Count("id"))
        .values_list("day", "total")
    )
    return {day: counts.get(day, 0) for day in (1, 2)}


def _completed_attendees():
    """Return users with attendance records for both Day 1 and Day 2."""
    User = get_user_model()
    completed_ids = (
        AttendanceLog.objects.order_by()
        .values("user_id")
        .annotate(day_count=Count("day", distinct=True))
        .filter(day_count=2)
        .values_list("user_id", flat=True)
    )
    return (
        User.objects.filter(pk__in=completed_ids, is_staff=False)
        .select_related("attendee_profile")
        .order_by("username")
    )


def _certificate_row(user):
    """Return the staff-list details for one certificate."""
    profile = getattr(user, "attendee_profile", None)
    return {
        "user_id": user.pk,
        "username": user.username,
        "full_name": certificate_display_name(user),
        "zone": (profile.zone_congregation if profile else "") or "—",
    }


def _generate_vouchers(day, count=100):
    """Add ``count`` new unique 6-digit vouchers for a day."""
    existing = set(AttendanceVoucher.objects.values_list("code", flat=True))
    codes = []
    attempts = 0
    while len(codes) < count and attempts < count * 50:
        code = generate_voucher_code()
        attempts += 1
        if code in existing:
            continue
        existing.add(code)
        codes.append(code)
    if codes:
        with transaction.atomic():
            AttendanceVoucher.objects.bulk_create(
                [AttendanceVoucher(day=day, code=code) for code in codes]
            )
    return len(codes)


def _clean_email(value):
    """Normalize the domain part of an email, keeping blank values blank."""
    email = (value or "").strip()
    if not email or "@" not in email:
        return email
    name, _, domain = email.rpartition("@")
    return f"{name}@{domain.lower()}"


def _username_base(first_name):
    """Build a Django-friendly base username from an attendee's first name."""
    return slugify(first_name).replace("-", "_")[:140] or "attendee"


def _normalize_name(value):
    """Compare names regardless of spacing or capitalization."""
    return " ".join(str(value or "").split()).casefold()


def _account_full_name(user):
    """Return the best available full name for an existing account."""
    profile = getattr(user, "attendee_profile", None)
    return (
        (profile.full_name if profile else "")
        or user.get_full_name()
        or user.first_name
    )


def _take_account(account_queues, key):
    """Pop the first account waiting for this key, or return ``None``."""
    queue = account_queues.get(key)
    if not queue:
        return None
    return queue.pop(0)


def _sync_attendee_users(attendees):
    """Create or update User accounts for uploaded attendees.

    A person is identified by their email **and** full name, so relatives who
    share one Gmail address still get one account each instead of overwriting
    each other (which used to make the account list shorter than the badge
    list and give accounts the wrong first name). An email that appears only
    once in the file and belongs to a single existing account is treated as the
    same person, so corrected spellings still update that account. Rows without
    an email are matched on full name to keep re-uploads idempotent.

    Staff accounts are never modified. Returns ``(created, updated,
    skipped_staff)`` counts.
    """
    User = get_user_model()
    created = updated = skipped_staff = 0
    reserved = {name.lower() for name in User.objects.values_list("username", flat=True)}

    email_counts = Counter()
    for attendee in attendees:
        cleaned = _clean_email(attendee.get("email", "")).casefold()
        if cleaned:
            email_counts[cleaned] += 1

    by_email = {}
    by_email_name = {}
    by_name = {}
    staff_emails = set()
    for user in User.objects.select_related("attendee_profile").order_by("pk"):
        email = _clean_email(user.email).casefold()
        if user.is_staff:
            if email:
                staff_emails.add(email)
            continue
        full_name = _normalize_name(_account_full_name(user))
        if email:
            by_email.setdefault(email, []).append(user)
            if full_name:
                by_email_name.setdefault((email, full_name), []).append(user)
        if full_name:
            by_name.setdefault(full_name, []).append(user)

    for attendee in attendees:
        first_name = attendee["first_name"]
        full_name = attendee.get("full_name") or first_name
        full_key = _normalize_name(full_name)
        email = _clean_email(attendee.get("email", ""))
        email_key = email.casefold()

        user = None
        if email_key:
            user = _take_account(by_email_name, (email_key, full_key))
            if (
                user is None
                and email_counts[email_key] == 1
                and len(by_email.get(email_key, [])) == 1
            ):
                user = _take_account(by_email, email_key)
            if user is None and email_key in staff_emails:
                skipped_staff += 1
                continue
        elif full_key:
            user = _take_account(by_name, full_key)

        profile_defaults = {
            "full_name": full_name,
            "zone_congregation": attendee.get("zone_congregation", ""),
        }

        if user is not None:
            if user.is_staff:
                skipped_staff += 1
                continue
            user.first_name = first_name
            if email:
                user.email = email
            # The requested password is applied on every upload.
            user.set_password(ACCOUNT_PASSWORD)
            with transaction.atomic():
                user.save()
                AttendeeProfile.objects.update_or_create(
                    user=user, defaults=profile_defaults
                )
            updated += 1
            continue

        base = _username_base(first_name)
        for attempt in range(50):
            candidate = base if attempt == 0 else f"{base}{attempt + 1}"
            if candidate.lower() in reserved:
                continue
            user = User(username=candidate, first_name=first_name, email=email)
            user.set_password(ACCOUNT_PASSWORD)
            try:
                with transaction.atomic():
                    user.save()
                    AttendeeProfile.objects.update_or_create(
                        user=user, defaults=profile_defaults
                    )
            except IntegrityError:
                # Another process won the username race; try the next suffix.
                continue
            reserved.add(candidate.lower())
            if email_key:
                by_email.setdefault(email_key, []).append(user)
                by_email_name.setdefault((email_key, full_key), []).append(user)
            if full_key:
                by_name.setdefault(full_key, []).append(user)
            created += 1
            break
        else:
            raise RuntimeError(f"Could not allocate a unique username for {first_name!r}.")

    return created, updated, skipped_staff

def home(request):
    return render(request, "registrations/home.html")

def _register(request, day):
    if request.user.is_authenticated:
        # Account holders use their dashboard instead of the public form.
        return redirect("user_dashboard")
    if day not in DAY_LABELS:
        return redirect("home")
    form = RegistrationForm(request.POST or None, request.FILES or None, day=day)
    if request.method == "POST" and form.is_valid():
        try:
            # The savepoint keeps the request usable if a concurrent submission
            # wins the database's unique-constraint race.
            with transaction.atomic():
                registration = form.save()
        except IntegrityError:
            form.add_error(None, "A registration with the same name and zone for this day may already exist. Please contact the organizers if you need help.")
        else:
            request.session["registration_name"] = registration.full_name
            request.session["registration_day"] = registration.get_day_display()
            return redirect("registration_success")
    return render(request, "registrations/register.html", {
        "form": form, "day": day, "day_label": DAY_LABELS[day], "day_date": DAY_DATES[day]
    })

def register_day1(request):
    return _register(request, "day1")

def register_day2(request):
    return _register(request, "day2")

def registration_success(request):
    name = request.session.pop("registration_name", None)
    day = request.session.pop("registration_day", None)
    if not name:
        return redirect("home")
    return render(request, "registrations/success.html", {"name": name, "day": day})


@require_http_methods(["GET", "POST"])
def walk_in_register(request):
    """Create an account for attendees not present in the uploaded sheet."""
    if request.user.is_authenticated:
        return redirect("user_dashboard")

    form = WalkInRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        full_name = form.cleaned_data["full_name"]
        zone = form.cleaned_data["zone_congregation"]
        first_name = extract_first_name(full_name)

        if not first_name:
            form.add_error("full_name", "Please enter a name with at least one word.")
        else:
            existing = AttendeeProfile.objects.filter(
                full_name__iexact=full_name, zone_congregation__iexact=zone
            ).select_related("user").first()

            if existing is not None:
                user = existing.user
                user.first_name = first_name
                user.set_password(ACCOUNT_PASSWORD)
                user.save()
                messages.success(
                    request,
                    f"An account already exists for you. Your username is {user.username} "
                    f"and your password is {ACCOUNT_PASSWORD}. Please log in below.",
                )
                return redirect("user_login")

            User = get_user_model()
            base = _username_base(first_name)
            reserved = {
                name.lower() for name in User.objects.values_list("username", flat=True)
            }
            created = False
            for attempt in range(50):
                username = base if attempt == 0 else f"{base}{attempt + 1}"
                if username.lower() in reserved:
                    continue
                try:
                    with transaction.atomic():
                        profile = AttendeeProfile.create_walk_in(
                            full_name=full_name,
                            zone_congregation=zone,
                            username=username,
                            first_name=first_name,
                            password=ACCOUNT_PASSWORD,
                        )
                except IntegrityError:
                    continue
                reserved.add(username.lower())
                created = True
                break

            if not created:
                form.add_error(
                    None, "Could not create an account. Please contact the organizers."
                )
            else:
                messages.success(
                    request,
                    f"Account created. Your username is {profile.user.username} "
                    f"and your password is {ACCOUNT_PASSWORD}. Please log in below.",
                )
                return redirect("user_login")

    return render(request, "registrations/walk_in_register.html", {"form": form})


@login_required(login_url="user_login")
def user_dashboard(request):
    """Attendee home: per-day attendance buttons and recorded confirmations."""
    setting_map = _get_day_settings()
    marked_days = set(
        AttendanceLog.objects.filter(user=request.user).values_list("day", flat=True)
    )
    days = []
    for day in (1, 2):
        setting = setting_map[day]
        marked = day in marked_days
        days.append({
            "number": day,
            "label": ATTENDANCE_DAY_LABELS[day],
            "open": setting.attendance_enabled,
            "marked": marked,
            "can_mark": setting.attendance_enabled and not marked,
        })

    logs = AttendanceLog.objects.filter(user=request.user).select_related(
        "voucher"
    ).order_by("-marked_at")
    return render(request, "registrations/user_dashboard.html", {
        "days": days,
        "logs": logs,
        "display_name": request.user.first_name or request.user.username,
    })


@require_http_methods(["GET", "POST"])
def user_logout(request):
    if request.user.is_authenticated:
        logout(request)
    return redirect("home")


def staff_required(user):
    return user.is_authenticated and user.is_staff

@require_http_methods(["GET", "POST"])
def admin_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("admin_dashboard")
    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user and user.is_staff:
            login(request, user)
            return redirect("admin_dashboard")
        error = "Invalid staff login. Please try again."
    return render(request, "registrations/admin_login.html", {"error": error})

@require_http_methods(["GET", "POST"])
def admin_logout(request):
    if request.user.is_authenticated:
        logout(request)
    return redirect("home")

@user_passes_test(staff_required, login_url="admin_login")
def admin_dashboard(request):
    counts = _attendance_counts()
    attendance_days = [
        {
            "number": day,
            "slug": slug,
            "label": ATTENDANCE_DAY_LABELS[day],
            "count": counts[day],
        }
        for slug, day in ATTENDANCE_DAY_BY_SLUG.items()
    ]
    return render(request, "registrations/admin_dashboard.html", {
        "attendance_days": attendance_days,
        "account_count": get_user_model().objects.filter(is_staff=False).count(),
    })


@user_passes_test(staff_required, login_url="admin_login")
def account_manager(request):
    """List attendee accounts; add one manually or import a spreadsheet."""
    User = get_user_model()
    accounts = (
        User.objects.filter(is_staff=False)
        .select_related("attendee_profile")
        .order_by("username")
    )
    q = request.GET.get("q", "").strip()
    if q:
        accounts = accounts.filter(
            Q(username__icontains=q)
            | Q(first_name__icontains=q)
            | Q(email__icontains=q)
            | Q(attendee_profile__full_name__icontains=q)
            | Q(attendee_profile__zone_congregation__icontains=q)
        )

    form = AccountCreateForm()
    upload_form = IDUploadForm()

    if request.method == "POST":
        if request.POST.get("action") == "import":
            upload_form = IDUploadForm(request.POST, request.FILES)
            if upload_form.is_valid():
                upload = upload_form.cleaned_data["spreadsheet"]
                try:
                    attendees = read_attendees(upload)
                except Exception as exc:
                    upload_form.add_error(
                        "spreadsheet", f"Could not read the spreadsheet: {exc}"
                    )
                else:
                    if not attendees:
                        upload_form.add_error(
                            "spreadsheet", "No names were found in the spreadsheet."
                        )
                    else:
                        with transaction.atomic():
                            created, updated, skipped = _sync_attendee_users(
                                attendees
                            )
                        messages.success(
                            request,
                            f"Imported {len(attendees)} attendee(s): "
                            f"{created} new account(s), {updated} updated, "
                            f"{skipped} skipped because the email belongs to a "
                            "staff account.",
                        )
                        return redirect("account_manager")
        else:
            form = AccountCreateForm(request.POST)
            if form.is_valid():
                data = form.cleaned_data
                try:
                    with transaction.atomic():
                        user = User.objects.create_user(
                            username=data["username"],
                            password=ACCOUNT_PASSWORD,
                            first_name=extract_first_name(data["full_name"]),
                            email=data["email"],
                        )
                        AttendeeProfile.objects.create(
                            user=user,
                            full_name=data["full_name"],
                            zone_congregation=data["zone_congregation"],
                            is_walk_in=True,
                        )
                except IntegrityError:
                    form.add_error("username", "That username is already taken.")
                else:
                    messages.success(
                        request,
                        f"Created account {user.username}. Password: {ACCOUNT_PASSWORD}.",
                    )
                    return redirect("account_manager")

    return render(request, "registrations/account_manager.html", {
        "accounts": accounts,
        "count": accounts.count(),
        "q": q,
        "form": form,
        "upload_form": upload_form,
        "account_password": ACCOUNT_PASSWORD,
    })


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["GET", "POST"])
def account_edit(request, pk):
    """Edit one attendee account's username and profile details."""
    user = get_object_or_404(
        get_user_model().objects.select_related("attendee_profile"),
        pk=pk,
        is_staff=False,
    )
    profile = getattr(user, "attendee_profile", None)
    if request.method == "POST":
        form = AccountEditForm(request.POST, user=user)
        if form.is_valid():
            data = form.cleaned_data
            with transaction.atomic():
                user.username = data["username"]
                user.first_name = data["first_name"]
                user.email = data["email"]
                user.save(update_fields=["username", "first_name", "email"])
                AttendeeProfile.objects.update_or_create(
                    user=user,
                    defaults={
                        "full_name": data["full_name"],
                        "zone_congregation": data["zone_congregation"],
                    },
                )
            messages.success(request, f"Updated account {user.username}.")
            return redirect("account_manager")
    else:
        form = AccountEditForm(
            user=user,
            initial={
                "username": user.username,
                "first_name": user.first_name,
                "full_name": (profile.full_name if profile else "") or user.get_full_name(),
                "zone_congregation": profile.zone_congregation if profile else "",
                "email": user.email,
            },
        )
    return render(request, "registrations/account_edit.html", {
        "form": form,
        "edited_user": user,
    })


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def account_reset_password(request, pk):
    """Reset one attendee account back to the shared conference password."""
    user = get_object_or_404(get_user_model(), pk=pk, is_staff=False)
    user.set_password(ACCOUNT_PASSWORD)
    user.save(update_fields=["password"])
    messages.success(
        request, f"Password for {user.username} reset to {ACCOUNT_PASSWORD}."
    )
    return redirect("account_manager")


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def account_delete(request, pk):
    """Delete one attendee account, unless attendance records still reference it."""
    user = get_object_or_404(get_user_model(), pk=pk, is_staff=False)
    username = user.username
    try:
        user.delete()
    except ProtectedError:
        messages.error(
            request,
            f"Cannot delete {username}: attendance or voucher records still reference it.",
        )
    else:
        messages.success(request, f"Deleted account {username}.")
    return redirect("account_manager")


@user_passes_test(staff_required, login_url="admin_login")
def admin_days(request):
    """Staff controls for turning each day's attendance on or off."""
    setting_map = _get_day_settings()
    voucher_stats = {
        row["day"]: row
        for row in AttendanceVoucher.objects.order_by()
        .values("day")
        .annotate(
            total=Count("id"),
            used=Count("id", filter=Q(is_used=True)),
        )
    }
    days = []
    for day in (1, 2):
        stats = voucher_stats.get(day, {"total": 0, "used": 0})
        days.append({
            "number": day,
            "label": ATTENDANCE_DAY_LABELS[day],
            "setting": setting_map[day],
            "voucher_count": stats["total"],
            "used_count": stats["used"],
        })
    return render(request, "registrations/admin_days.html", {"days": days})


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def day_toggle(request, day):
    """Turn a day's attendance on/off immediately and save it."""
    if day not in ATTENDANCE_DAY_LABELS:
        return redirect("admin_days")
    setting = _get_day_settings()[day]
    setting.attendance_enabled = request.POST.get("enabled") == "on"
    setting.save()
    state = "on" if setting.attendance_enabled else "off"
    messages.success(request, f"Day {day} attendance is now {state}.")
    return redirect("admin_days")


@user_passes_test(staff_required, login_url="admin_login")
def admin_vouchers(request, day):
    """List generated vouchers for one day."""
    if day not in ATTENDANCE_DAY_LABELS:
        return redirect("admin_days")
    vouchers = AttendanceVoucher.objects.filter(day=day).order_by("code")
    total = vouchers.count()
    used = vouchers.filter(is_used=True).count()
    return render(request, "registrations/admin_vouchers.html", {
        "day": day,
        "day_label": ATTENDANCE_DAY_LABELS[day],
        "vouchers": vouchers,
        "total": total,
        "used": used,
        "available": total - used,
    })


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def voucher_generate(request, day):
    """Generate 100 additional unique single-use vouchers for a day."""
    if day not in ATTENDANCE_DAY_LABELS:
        return redirect("admin_days")
    created = _generate_vouchers(day, 100)
    messages.success(request, f"Generated {created} new voucher(s) for Day {day}.")
    return redirect("admin_vouchers", day=day)


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def voucher_clear(request, day):
    """Delete all vouchers and check-ins for one day so codes can be regenerated."""
    if day not in ATTENDANCE_DAY_LABELS:
        return redirect("admin_days")
    with transaction.atomic():
        checks = AttendanceLog.objects.filter(day=day).count()
        vouchers = AttendanceVoucher.objects.filter(day=day).count()
        AttendanceLog.objects.filter(day=day).delete()
        AttendanceVoucher.objects.filter(day=day).delete()
    if checks or vouchers:
        messages.success(
            request,
            f"Cleared {vouchers} voucher(s) and {checks} check-in(s) for Day {day}. "
            "Generate fresh codes when ready.",
        )
    else:
        messages.success(request, f"Day {day} already has no vouchers or check-ins.")
    return redirect("admin_vouchers", day=day)


@user_passes_test(staff_required, login_url="admin_login")
def voucher_sheet(request, day):
    """Printable, cuttable voucher sheet (100 slips per page)."""
    if day not in ATTENDANCE_DAY_LABELS:
        return redirect("admin_days")
    paper = request.GET.get("paper", "a4")
    if paper not in {"a4", "letter"}:
        paper = "a4"
    vouchers = list(AttendanceVoucher.objects.filter(day=day).order_by("code"))
    pages = [vouchers[i:i + 100] for i in range(0, len(vouchers), 100)] or [[]]
    return render(request, "registrations/voucher_sheet.html", {
        "day": day,
        "day_label": ATTENDANCE_DAY_LABELS[day],
        "pages": pages,
        "count": len(vouchers),
        "paper": paper,
        "attendance_enabled": _get_day_settings()[day].attendance_enabled,
    })


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["GET"])
def voucher_pdf(request, day):
    """Download the printable voucher cut-sheet as a PDF."""
    if day not in ATTENDANCE_DAY_LABELS:
        return redirect("admin_days")
    paper = request.GET.get("paper", "a4")
    if paper not in {"a4", "letter"}:
        paper = "a4"
    vouchers = list(AttendanceVoucher.objects.filter(day=day).order_by("code"))
    return _cached_bytes_response(
        request,
        cache_key=voucher_sheet_cache_key(vouchers, day, paper),
        render_bytes=lambda: render_voucher_sheet_pdf(vouchers, day, paper),
        content_type="application/pdf",
        filename=f"vouchers_day{day}_{paper}.pdf",
        disposition="attachment",
    )


@require_http_methods(["GET", "POST"])
def user_login(request):
    """Attendee sign-in; successful login goes to the user dashboard."""
    if request.user.is_authenticated:
        return redirect("user_dashboard")
    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        # Usernames are the attendee's first name and are matched
        # case-insensitively; the password remains the shared YA2026 password.
        User = get_user_model()
        match = User.objects.filter(username__iexact=username).order_by("pk")
        user_obj = match.filter(username=username).first() or match.first()
        user = (
            authenticate(request, username=user_obj.username, password=password)
            if user_obj
            else None
        )
        if user is not None:
            login(request, user)
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect("user_dashboard")
        error = "Invalid username or password."
    return render(request, "registrations/attendance_login.html", {"error": error})


# Backward-compatible alias for older imports.
attendance_login = user_login


@login_required(login_url="user_login")
@require_http_methods(["GET", "POST"])
def attendance_mark(request, day):
    """Redeem a 6-digit voucher for one day and confirm on the dashboard."""
    if day not in ATTENDANCE_DAY_LABELS:
        messages.error(request, "Invalid attendance day. Please choose Day 1 or Day 2.")
        return redirect("user_dashboard")

    setting = _get_day_settings()[day]
    already_marked = AttendanceLog.objects.filter(user=request.user, day=day).exists()
    error = None

    if request.method == "POST":
        if already_marked:
            error = f"Your attendance for Day {day} has already been recorded."
        elif not setting.attendance_enabled:
            error = (
                f"Attendance for Day {day} is currently closed. "
                "Please wait for the organizers to open it."
            )
        else:
            code = request.POST.get("code", "").strip()
            if len(code) != 6 or not code.isdigit():
                error = "Enter a valid 6-digit voucher code."
            else:
                try:
                    AttendanceLog.mark(user=request.user, day=day, code=code)
                except AttendanceVoucher.DoesNotExist:
                    error = "That voucher code was not found. Please check the slip and try again."
                except ValidationError as exc:
                    error = exc.messages[0] if hasattr(exc, "messages") else str(exc)
                else:
                    messages.success(
                        request, f"Day {day} attendance recorded successfully."
                    )
                    return redirect("user_dashboard")

    if error:
        messages.error(request, error)
        return redirect("user_dashboard")

    return render(request, "registrations/attendance_mark.html", {
        "day": day,
        "day_label": ATTENDANCE_DAY_LABELS[day],
        "open": setting.attendance_enabled,
        "error": error,
        "already_marked": already_marked,
    })


@user_passes_test(staff_required, login_url="admin_login")
def attendee_list(request, day):
    """Show live voucher check-ins for one conference day."""
    if day not in ATTENDANCE_DAY_BY_SLUG:
        return redirect("admin_dashboard")
    day_number = ATTENDANCE_DAY_BY_SLUG[day]
    rows = _attendance_rows(day_number)
    return render(request, "registrations/attendee_list.html", {
        "rows": rows,
        "day": day,
        "day_number": day_number,
        "day_label": ATTENDANCE_DAY_LABELS[day_number],
        "day_date": DAY_DATES[day],
        "count": len(rows),
    })

@user_passes_test(staff_required, login_url="admin_login")
def export_attendees(request, day):
    if day not in DAY_LABELS:
        return redirect("admin_dashboard")
    records = ConferenceRegistration.objects.filter(day=day).order_by("full_name")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{day}_attendees.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Full Name", "Zone / Congregation", "Day", "Payment Status", "Payment Method", "Receipt", "Registered At"])
    for r in records:
        writer.writerow([r.full_name, r.zone_congregation, r.get_day_display(), r.get_payment_status_display(),
                         r.get_payment_method_display(), r.receipt.url if r.receipt else "", r.created_at.strftime("%Y-%m-%d %H:%M")])
    return response


@user_passes_test(staff_required, login_url="admin_login")
def certificate_list(request):
    """List attendees who completed both days and can receive a certificate."""
    attendees = [_certificate_row(user) for user in _completed_attendees()]
    return render(request, "registrations/certificate_list.html", {
        "attendees": attendees,
        "count": len(attendees),
    })


def _cached_bytes_response(
    request, *, cache_key, render_bytes, content_type, filename, disposition="inline"
):
    """Serve generated bytes with a cheap revalidation path.

    Image rendering is by far the slowest part of the certificate and badge
    pages. An ``ETag`` lets the browser ask "still current?" and get a tiny
    304 response instead of re-rendering and re-downloading. The tag includes
    the template file's modification time, so replacing the artwork still
    takes effect immediately.
    """
    etag = '"%s"' % hashlib.sha1(cache_key.encode("utf-8")).hexdigest()
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponseNotModified()
    else:
        response = HttpResponse(render_bytes(), content_type=content_type)
    response["ETag"] = etag
    # Staff-only content: the browser may keep it, but must revalidate.
    response["Cache-Control"] = "private, no-cache"
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    return response


@user_passes_test(staff_required, login_url="admin_login")
def certificate_png(request, pk):
    """Return one attendee's certificate as a PNG image."""
    user = get_object_or_404(_completed_attendees(), pk=pk)
    filename = slugify(user.username) or f"attendee-{user.pk}"
    disposition = "attachment" if request.GET.get("download") else "inline"
    return _cached_bytes_response(
        request,
        cache_key=f"{certificate_cache_key(user)}:png",
        render_bytes=lambda: render_certificate_png(user),
        content_type="image/png",
        filename=f"certificate_{filename}.png",
        disposition=disposition,
    )


@user_passes_test(staff_required, login_url="admin_login")
def certificate_image(request, pk):
    """Return one certificate as a print-quality JPEG for the print sheet."""
    user = get_object_or_404(_completed_attendees(), pk=pk)
    filename = slugify(user.username) or f"attendee-{user.pk}"
    return _cached_bytes_response(
        request,
        cache_key=f"{certificate_cache_key(user)}:jpg",
        render_bytes=lambda: render_certificate_jpeg(user),
        content_type="image/jpeg",
        filename=f"certificate_{filename}.jpg",
    )


@user_passes_test(staff_required, login_url="admin_login")
def certificate_pdf(request, pk):
    """Return one attendee's certificate as an A4 landscape PDF."""
    user = get_object_or_404(_completed_attendees(), pk=pk)
    filename = slugify(user.username) or f"attendee-{user.pk}"
    return _cached_bytes_response(
        request,
        cache_key=f"{certificate_cache_key(user)}:pdf",
        render_bytes=lambda: render_certificate_pdf(user),
        content_type="application/pdf",
        filename=f"certificate_{filename}.pdf",
        disposition="attachment",
    )


@user_passes_test(staff_required, login_url="admin_login")
def certificate_print(request):
    """Print all completed certificates, or one with ?user=<id>."""
    attendees = [_certificate_row(user) for user in _completed_attendees()]
    user_id = request.GET.get("user", "").strip()
    if user_id:
        try:
            user_id = int(user_id)
        except ValueError:
            user_id = None
        if user_id is not None:
            user = get_object_or_404(_completed_attendees(), pk=user_id)
            attendees = [_certificate_row(user)]

    return render(request, "registrations/certificate_print.html", {
        "attendees": attendees,
        "count": len(attendees),
    })


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["GET"])
def certificate_manual(request):
    """Type a name and preview or download a certificate without an account."""
    form = ManualCertificateForm(request.GET or None)
    name = form.cleaned_data["full_name"] if form.is_valid() else ""
    return render(request, "registrations/certificate_manual.html", {
        "form": form,
        "name": name,
        "display_name": certificate_name_for_manual(name),
    })


def _manual_certificate_name(request):
    """Return (name, display_name) for a valid manual certificate request."""
    form = ManualCertificateForm(request.GET or None)
    if not form.is_valid():
        return None
    name = form.cleaned_data["full_name"]
    return name, certificate_name_for_manual(name)


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["GET"])
def certificate_manual_png(request):
    """Return a manually named certificate as a PNG image."""
    cleaned = _manual_certificate_name(request)
    if not cleaned:
        return redirect("certificate_manual")
    name, display = cleaned
    filename = slugify(display) or "certificate"
    disposition = "attachment" if request.GET.get("download") else "inline"
    return _cached_bytes_response(
        request,
        cache_key=f"{manual_certificate_cache_key(name)}:png",
        render_bytes=lambda: render_name_png(name),
        content_type="image/png",
        filename=f"certificate_{filename}.png",
        disposition=disposition,
    )


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["GET"])
def certificate_manual_pdf(request):
    """Return a manually named certificate as an A4 landscape PDF."""
    cleaned = _manual_certificate_name(request)
    if not cleaned:
        return redirect("certificate_manual")
    name, display = cleaned
    filename = slugify(display) or "certificate"
    return _cached_bytes_response(
        request,
        cache_key=f"{manual_certificate_cache_key(name)}:pdf",
        render_bytes=lambda: render_name_pdf(name),
        content_type="application/pdf",
        filename=f"certificate_{filename}.pdf",
        disposition="attachment",
    )


@user_passes_test(staff_required, login_url="admin_login")
def id_generator(request):
    """Upload an applicant spreadsheet to regenerate IDs and sync accounts."""
    if request.method == "POST":
        form = IDUploadForm(request.POST, request.FILES)
        if form.is_valid():
            upload = form.cleaned_data["spreadsheet"]
            try:
                attendees = read_attendees(upload)
            except Exception as exc:
                form.add_error("spreadsheet", f"Could not read the spreadsheet: {exc}")
            else:
                if not attendees:
                    form.add_error("spreadsheet", "No names were found in the spreadsheet.")
                else:
                    try:
                        with transaction.atomic():
                            created, updated, skipped = _sync_attendee_users(attendees)
                            EventID.objects.all().delete()
                            EventID.objects.bulk_create([
                                EventID(
                                    full_name=row["full_name"],
                                    first_name=row["first_name"],
                                    email=_clean_email(row["email"]),
                                    source_file=upload.name,
                                )
                                for row in attendees
                            ])
                    except (IntegrityError, RuntimeError) as exc:
                        form.add_error("spreadsheet", f"Could not save accounts or badges: {exc}")
                    else:
                        note = f"Generated {len(attendees)} event ID(s)."
                        changes = []
                        if created:
                            changes.append(f"created {created} account(s)")
                        if updated:
                            changes.append(f"updated {updated} account(s)")
                        if skipped:
                            changes.append(f"skipped {skipped} staff account(s)")
                        if changes:
                            note += " Accounts: " + ", ".join(changes) + "."
                        messages.success(request, note)
                        return redirect("id_preview")
    else:
        form = IDUploadForm()
    return render(request, "registrations/id_generator.html", {
        "form": form,
        "count": EventID.objects.count(),
    })


@user_passes_test(staff_required, login_url="admin_login")
def id_add(request):
    """Add one badge by typing the attendee name."""
    if request.method == "POST":
        form = IDBadgeForm(request.POST)
        if form.is_valid():
            name = form.cleaned_data["name"]
            first_name = extract_first_name(name)
            if not first_name:
                form.add_error("name", "Enter a name with at least one letter.")
            else:
                EventID.objects.create(
                    full_name=name,
                    first_name=first_name,
                    source_file="Manual entry",
                )
                messages.success(request, f"Added event ID for {first_name.capitalize()}.")
                return redirect("id_preview")
    else:
        form = IDBadgeForm()
    return render(request, "registrations/id_add.html", {"form": form})


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def id_edit(request, pk):
    """Update the name of one generated badge."""
    badge = EventID.objects.filter(pk=pk).first()
    if badge is None:
        messages.error(
            request,
            "That event ID no longer exists. Reload the badge list and try again.",
        )
        return redirect("id_preview")
    form = IDBadgeForm(request.POST)
    if form.is_valid():
        name = form.cleaned_data["name"]
        first_name = extract_first_name(name)
        if not first_name:
            form.add_error("name", "Enter a name with at least one letter.")
        else:
            badge.full_name = name
            badge.first_name = first_name
            badge.save(update_fields=["full_name", "first_name"])
            messages.success(request, f"Updated event ID {badge.badge_number}.")
            return redirect("id_preview")
    messages.error(request, "Could not update that ID. Check the name.")
    return redirect("id_preview")


@user_passes_test(staff_required, login_url="admin_login")
@require_http_methods(["POST"])
def id_clear(request):
    """Remove all generated event IDs."""
    removed = EventID.objects.count()
    EventID.objects.all().delete()
    messages.success(request, f"Cleared {removed} generated event ID(s).")
    return redirect("id_generator")


@user_passes_test(staff_required, login_url="admin_login")
@never_cache
def id_preview(request):
    badges = list(EventID.objects.all())
    if not badges:
        return redirect("id_generator")
    return render(request, "registrations/id_preview.html", {
        "badges": badges,
        "count": len(badges),
    })


@user_passes_test(staff_required, login_url="admin_login")
def id_print(request):
    badges = EventID.objects.all()
    if not badges.exists():
        return redirect("id_generator")
    return render(request, "registrations/id_print.html", {
        "badges": badges,
        "count": badges.count(),
    })


@user_passes_test(staff_required, login_url="admin_login")
def id_badge_png(request, pk):
    badge = get_object_or_404(EventID, pk=pk)
    disposition = "attachment" if request.GET.get("download") else "inline"
    return _cached_bytes_response(
        request,
        cache_key=f"{badge_cache_key(badge)}:png",
        render_bytes=lambda: render_badge(badge),
        content_type="image/png",
        filename=f"{badge.badge_number}.png",
        disposition=disposition,
    )


@user_passes_test(staff_required, login_url="admin_login")
def id_badge_thumb(request, pk):
    """Return a small JPEG preview used by the badge grid (not for printing)."""
    badge = get_object_or_404(EventID, pk=pk)
    return _cached_bytes_response(
        request,
        cache_key=f"{badge_cache_key(badge)}:thumb",
        render_bytes=lambda: render_badge_thumbnail(badge),
        content_type="image/jpeg",
        filename=f"{badge.badge_number}_preview.jpg",
    )


@user_passes_test(staff_required, login_url="admin_login")
def id_badges_zip(request):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for badge in EventID.objects.all():
            archive.writestr(
                f"{badge.badge_number}_{badge.first_name}.png",
                render_badge(badge, optimize=True),
            )
    response = HttpResponse(buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="event_ids.zip"'
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    return response
