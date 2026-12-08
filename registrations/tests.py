"""Smoke tests for the conference registration and staff views."""

import io
import tempfile
import zipfile

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import Workbook
from PIL import Image, ImageChops

from .certificates import (
    CERTIFICATE_IMAGE_NAME,
    NAME_BOX as CERTIFICATE_NAME_BOX,
    certificate_display_name,
    render_certificate_pdf,
    render_certificate_png,
)
from .id_cards import (
    BADGE_IMAGE_NAME,
    NAME_BOX,
    OUTPUT_HEIGHT,
    OUTPUT_WIDTH,
    SOURCE_HEIGHT,
    SOURCE_WIDTH,
    extract_first_name,
    format_badge_name,
    render_badge,
)
from .models import (
    AttendanceLog,
    AttendanceVoucher,
    AttendeeProfile,
    ConferenceDaySetting,
    ConferenceRegistration,
    EventID,
)


class PublicPagesTests(TestCase):
    def test_home_lists_both_days(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Blessed to Be a Blessing")
        self.assertContains(response, "Day 1")
        self.assertContains(response, "Day 2")
        self.assertContains(response, reverse("user_dashboard"))
        self.assertContains(response, reverse("walk_in_register"))

    def test_mobile_navigation_is_available(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, 'id="menu-toggle"')
        self.assertContains(response, 'aria-controls="mobile-menu"')
        self.assertContains(response, 'id="mobile-menu"')
        self.assertContains(response, reverse("admin_login"))

    def test_day_registration_pages_are_distinct(self):
        day1 = self.client.get(reverse("register_day1"))
        day2 = self.client.get(reverse("register_day2"))
        self.assertContains(day1, "Day 1 Registration")
        self.assertContains(day2, "Day 2 Registration")
        self.assertContains(day1, "December 8, 2026")
        self.assertContains(day2, "December 9, 2026")


class RegistrationFlowTests(TestCase):
    def setUp(self):
        temporary_media = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_media.cleanup)
        media_override = override_settings(MEDIA_ROOT=temporary_media.name)
        media_override.enable()
        self.addCleanup(media_override.disable)

    @staticmethod
    def payload(**overrides):
        data = {
            "full_name": "Juan Dela Cruz",
            "zone_congregation": "Zone 1",
            "payment_status": "not_fully_paid",
            "payment_method": "cash",
        }
        data.update(overrides)
        return data

    def test_registration_saves_the_requested_day(self):
        response = self.client.post(reverse("register_day1"), self.payload())
        self.assertRedirects(response, reverse("registration_success"))
        registration = ConferenceRegistration.objects.get()
        self.assertEqual(registration.day, "day1")

        self.client.post(reverse("register_day2"), self.payload())
        self.assertEqual(ConferenceRegistration.objects.filter(day="day2").count(), 1)
        self.assertEqual(ConferenceRegistration.objects.count(), 2)

    def test_fully_paid_gcash_requires_receipt(self):
        response = self.client.post(
            reverse("register_day1"),
            self.payload(payment_status="fully_paid", payment_method="gcash"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ConferenceRegistration.objects.exists())
        self.assertIn("receipt", response.context["form"].errors)

    def test_fully_paid_gcash_accepts_a_small_receipt(self):
        receipt = SimpleUploadedFile("receipt.png", b"fake-png-content", content_type="image/png")
        response = self.client.post(
            reverse("register_day2"),
            self.payload(payment_status="fully_paid", payment_method="gcash", receipt=receipt),
        )
        self.assertRedirects(response, reverse("registration_success"))
        registration = ConferenceRegistration.objects.get()
        self.assertTrue(registration.receipt)
        self.assertTrue(registration.requires_receipt)

    def test_duplicate_registration_for_same_day_is_rejected(self):
        self.client.post(reverse("register_day1"), self.payload())
        response = self.client.post(reverse("register_day1"), self.payload())
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertEqual(ConferenceRegistration.objects.count(), 1)


class StaffAreaTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="staff", password="StrongPass123!", is_staff=True
        )

    def test_anonymous_and_non_staff_users_cannot_open_dashboard(self):
        response = self.client.get(reverse("admin_dashboard"))
        self.assertRedirects(response, f"{reverse('admin_login')}?next={reverse('admin_dashboard')}")

        get_user_model().objects.create_user(username="member", password="StrongPass123!")
        self.client.login(username="member", password="StrongPass123!")
        response = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_staff_login_and_dashboard_attendance_counts(self):
        response = self.client.post(
            reverse("admin_login"), {"username": "staff", "password": "StrongPass123!"}
        )
        self.assertRedirects(response, reverse("admin_dashboard"))

        attendee = get_user_model().objects.create_user(
            username="ana", first_name="Ana", password="YA2026"
        )
        ConferenceDaySetting.objects.filter(day__in=[1, 2]).update(
            attendance_enabled=True
        )
        AttendanceVoucher.objects.create(day=1, code="111101")
        AttendanceVoucher.objects.create(day=2, code="222202")
        AttendanceLog.mark(user=attendee, day=1, code="111101")
        AttendanceLog.mark(user=attendee, day=2, code="222202")

        dashboard = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(
            [item["count"] for item in dashboard.context["attendance_days"]], [1, 1]
        )
        self.assertContains(dashboard, "1 checked in")
        self.assertNotContains(dashboard, "Total Registrants")
        self.assertNotContains(dashboard, "Live Attendance")

    def test_attendee_page_shows_live_checkin_table(self):
        self.client.force_login(self.user)
        attendee = get_user_model().objects.create_user(
            username="vince", first_name="Vince", password="YA2026"
        )
        AttendeeProfile.objects.create(
            user=attendee,
            full_name="Vince Alshie Valdez",
            zone_congregation="D30K Mandaragat Batch 1",
        )
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        AttendanceVoucher.objects.create(day=1, code="010384")
        AttendanceLog.mark(user=attendee, day=1, code="010384")

        page = self.client.get(reverse("attendee_list", args=["day1"]))
        self.assertEqual(page.context["count"], 1)
        self.assertContains(page, "Username / First name")
        self.assertContains(page, "Voucher used")
        self.assertContains(page, "Recorded at")
        self.assertContains(page, "vince")
        self.assertContains(page, "(Vince)")
        self.assertContains(page, "Vince Alshie Valdez")
        self.assertContains(page, "D30K Mandaragat Batch 1")
        self.assertContains(page, "010384")
        self.assertNotContains(page, "Export CSV")


class EventIDTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="badge_staff", password="StrongPass123!", is_staff=True
        )
        self.client.force_login(self.user)

    @staticmethod
    def make_xlsx(rows):
        workbook = Workbook()
        sheet = workbook.active
        for row in rows:
            sheet.append(row)
        buffer = io.BytesIO()
        workbook.save(buffer)
        buffer.seek(0)
        return SimpleUploadedFile(
            "applicants.xlsx",
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_upload_extracts_first_names_and_serves_badges(self):
        upload = self.make_xlsx([
            ["Full Name", "Zone / Congregation"],
            ["Juan Dela Cruz", "Zone 1"],
            ["Maria Santos", "Zone 2"],
        ])
        response = self.client.post(reverse("id_generator"), {"spreadsheet": upload})
        self.assertRedirects(response, reverse("id_preview"))

        badges = list(EventID.objects.all())
        self.assertEqual([badge.first_name for badge in badges], ["Juan", "Maria"])
        self.assertEqual(badges[0].badge_number, "YA-0001")

        preview = self.client.get(reverse("id_preview"))
        self.assertContains(preview, "Juan")
        self.assertContains(preview, "YA-0001")
        self.assertContains(preview, reverse("id_badges_zip"))

        png = self.client.get(reverse("id_badge_png", args=[badges[0].pk]))
        self.assertEqual(png.status_code, 200)
        self.assertEqual(png["Content-Type"], "image/png")
        self.assertTrue(png.content.startswith(b"\x89PNG"))

        printable = self.client.get(reverse("id_print"))
        self.assertEqual(printable.status_code, 200)
        self.assertContains(printable, "print-grid")

        archive = self.client.get(reverse("id_badges_zip"))
        self.assertEqual(archive.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(archive.content)) as zipped:
            self.assertEqual(len(zipped.namelist()), 2)

    def test_upload_replaces_previous_badges(self):
        self.client.post(
            reverse("id_generator"),
            {"spreadsheet": self.make_xlsx([["Full Name"], ["Old Name Here"]])},
        )
        self.client.post(
            reverse("id_generator"),
            {"spreadsheet": self.make_xlsx([["Full Name"], ["New Name Here"]])},
        )
        self.assertEqual(EventID.objects.count(), 1)
        self.assertEqual(EventID.objects.get().first_name, "New")

    def test_reversed_name_format_uses_first_name_after_comma(self):
        upload = self.make_xlsx([["Full Name"], ["Dela Cruz, Juan"]])
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})
        self.assertEqual(EventID.objects.get().first_name, "Juan")

    def test_upload_creates_user_accounts_from_email_column(self):
        upload = self.make_xlsx([
            ["Full Name", "Gmail"],
            ["Juan Dela Cruz", "Juan.Cruz@GMAIL.COM"],
            ["Maria Santos", "maria.santos@gmail.com"],
        ])
        response = self.client.post(reverse("id_generator"), {"spreadsheet": upload})
        self.assertRedirects(response, reverse("id_preview"))

        User = get_user_model()
        juan = User.objects.get(username="juan")
        maria = User.objects.get(username="maria")
        self.assertEqual(juan.first_name, "Juan")
        self.assertEqual(juan.email, "Juan.Cruz@gmail.com")
        self.assertTrue(juan.check_password("YA2026"))
        self.assertEqual(maria.email, "maria.santos@gmail.com")
        self.assertTrue(maria.check_password("YA2026"))

        badge = EventID.objects.get(first_name="Juan")
        self.assertEqual(badge.full_name, "Juan Dela Cruz")
        self.assertEqual(badge.email, "Juan.Cruz@gmail.com")

    def test_duplicate_first_names_get_suffixes_only_when_needed(self):
        upload = self.make_xlsx([
            ["Full Name", "Email Address"],
            ["Juan Cruz", "juan.cruz@gmail.com"],
            ["Juan Santos", "juan.santos@gmail.com"],
            ["Juan Reyes", "juan.reyes@gmail.com"],
            ["Maria Santos", "maria@gmail.com"],
        ])
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})

        User = get_user_model()
        self.assertEqual(
            sorted(
                User.objects.exclude(username="badge_staff").values_list(
                    "username", flat=True
                )
            ),
            ["juan", "juan2", "juan3", "maria"],
        )
        # The badge itself still shows only the plain first name.
        self.assertEqual(
            list(EventID.objects.values_list("first_name", flat=True)),
            ["Juan", "Juan", "Juan", "Maria"],
        )

    def test_existing_account_is_updated_by_email_without_renaming(self):
        User = get_user_model()
        existing = User.objects.create_user(
            username="old_juan",
            email="juan@example.com",
            password="OldPass123!",
            first_name="Old",
        )
        upload = self.make_xlsx([
            ["Full Name", "Gmail"],
            ["Dela Cruz, Juan", "juan@example.com"],
        ])
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})

        existing.refresh_from_db()
        self.assertEqual(existing.first_name, "Juan")
        self.assertEqual(existing.username, "old_juan")
        self.assertTrue(existing.check_password("YA2026"))
        self.assertEqual(EventID.objects.get().first_name, "Juan")

    def test_csv_upload_with_email_creates_accounts(self):
        upload = SimpleUploadedFile(
            "applicants.csv",
            b"Full Name,Gmail\nPedro Cruz,pedro@gmail.com\nAna Santos,ana@gmail.com\n",
            content_type="text/csv",
        )
        response = self.client.post(reverse("id_generator"), {"spreadsheet": upload})
        self.assertRedirects(response, reverse("id_preview"))

        User = get_user_model()
        self.assertTrue(
            User.objects.filter(username="pedro", email="pedro@gmail.com").exists()
        )
        self.assertTrue(
            User.objects.filter(username="ana", email="ana@gmail.com").exists()
        )

    def test_upload_without_email_column_still_works(self):
        upload = self.make_xlsx([["Full Name"], ["Juan Dela Cruz"]])
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})
        user = get_user_model().objects.get(username="juan")
        self.assertEqual(user.email, "")
        self.assertEqual(EventID.objects.get().email, "")

    def test_staff_account_matching_email_is_not_modified(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username="guard",
            email="guard@gmail.com",
            password="StrongPass123!",
            is_staff=True,
        )
        upload = self.make_xlsx([["Full Name", "Gmail"], ["Juan Cruz", "guard@gmail.com"]])
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})

        staff.refresh_from_db()
        self.assertTrue(staff.check_password("StrongPass123!"))
        self.assertEqual(staff.first_name, "")

    def test_clear_removes_all_badges(self):
        self.client.post(
            reverse("id_generator"),
            {"spreadsheet": self.make_xlsx([["Full Name"], ["Juan Dela Cruz"]])},
        )
        self.assertEqual(EventID.objects.count(), 1)

        response = self.client.post(reverse("id_clear"))
        self.assertRedirects(response, reverse("id_generator"), fetch_redirect_response=False)
        self.assertEqual(EventID.objects.count(), 0)

        generator = self.client.get(reverse("id_generator"))
        self.assertContains(generator, "Cleared 1 generated event ID")

    def test_add_single_badge_by_typed_name(self):
        response = self.client.post(reverse("id_add"), {"name": "Maria Santos"})
        self.assertRedirects(response, reverse("id_preview"))

        badge = EventID.objects.get()
        self.assertEqual(badge.full_name, "Maria Santos")
        self.assertEqual(badge.first_name, "Maria")

        add_page = self.client.get(reverse("id_add"))
        self.assertNotContains(add_page, 'name="font_size"')
        self.assertNotContains(add_page, 'name="is_bold"')

        preview = self.client.get(reverse("id_preview"))
        self.assertContains(preview, "+ Add ID")
        self.assertContains(preview, "Edit badge name")
        self.assertNotContains(preview, "Upload another file")
        self.assertNotContains(preview, 'name="font_size"')
        self.assertNotContains(preview, 'name="is_bold"')

    def test_edit_badge_updates_name_only(self):
        badge = EventID.objects.create(first_name="Juan", full_name="Juan Dela Cruz")

        response = self.client.post(
            reverse("id_edit", args=[badge.pk]),
            {"name": "Pedro Cruz"},
        )
        self.assertRedirects(response, reverse("id_preview"), fetch_redirect_response=False)

        badge.refresh_from_db()
        self.assertEqual(badge.first_name, "Pedro")
        self.assertEqual(badge.full_name, "Pedro Cruz")

    def test_title_stays_with_first_name_on_badge(self):
        self.assertEqual(extract_first_name("Ps. Myrna"), "Ps. Myrna")
        self.assertEqual(
            extract_first_name("Dela Cruz, Ps. Myrna Santos"), "Ps. Myrna"
        )
        self.assertEqual(format_badge_name("ps. MYRNA"), "Ps. Myrna")

        badge = EventID.objects.create(first_name="Myrna", full_name="Myrna")
        response = self.client.post(
            reverse("id_edit", args=[badge.pk]),
            {"name": "Ps. Myrna"},
        )
        self.assertRedirects(response, reverse("id_preview"), fetch_redirect_response=False)

        badge.refresh_from_db()
        self.assertEqual(badge.first_name, "Ps. Myrna")
        self.assertEqual(badge.full_name, "Ps. Myrna")

    def test_suffix_is_never_used_as_a_first_name(self):
        self.assertEqual(extract_first_name("Dela Cruz, Juan, Jr."), "Juan")
        self.assertEqual(extract_first_name("Juan Dela Cruz, Jr."), "Juan")
        self.assertEqual(extract_first_name("Dela Cruz, Jr., Juan"), "Juan")
        self.assertEqual(extract_first_name("Jr."), "")

    def test_all_caps_names_are_normalized(self):
        self.assertEqual(extract_first_name("DELA CRUZ, JUAN"), "Juan")
        self.assertEqual(extract_first_name("PS. MYRNA SANTOS"), "Ps. Myrna")
        self.assertEqual(extract_first_name("juan dela cruz"), "Juan")

    def test_split_first_and_last_name_columns(self):
        upload = self.make_xlsx([
            ["Last Name", "First Name", "Gmail"],
            ["Dela Cruz", "Juan", "juan@gmail.com"],
            ["Santos", "Maria", "maria@gmail.com"],
        ])
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})

        self.assertEqual(
            list(EventID.objects.values_list("first_name", flat=True)),
            ["Juan", "Maria"],
        )
        self.assertEqual(
            list(EventID.objects.values_list("full_name", flat=True)),
            ["Juan Dela Cruz", "Maria Santos"],
        )

    def test_edit_from_stale_page_shows_friendly_error(self):
        response = self.client.post(
            reverse("id_edit", args=[99999]), {"name": "Pedro Cruz"}, follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "no longer exists")
        self.assertRedirects(response, reverse("id_generator"))

    def test_badge_uses_fixed_140px_bold_font(self):
        badge = EventID(first_name="Juan", full_name="Juan")
        rendered = Image.open(io.BytesIO(render_badge(badge))).convert("RGB")
        source = Image.open(finders.find(BADGE_IMAGE_NAME)).convert("RGB")
        source = source.resize(rendered.size, Image.Resampling.LANCZOS)
        diff = ImageChops.difference(rendered, source).getbbox()

        self.assertIsNotNone(diff)
        # 140px bold text is about 100px tall in the 1200 × 800 output image.
        self.assertGreaterEqual(diff[3] - diff[1], 90)
        self.assertLessEqual(diff[3] - diff[1], 150)

    def test_badge_only_draws_name_on_source_image(self):
        badge = EventID.objects.create(first_name="Juan", full_name="Juan Dela Cruz")
        rendered = Image.open(io.BytesIO(render_badge(badge))).convert("RGB")
        self.assertEqual(rendered.size, (OUTPUT_WIDTH, OUTPUT_HEIGHT))

        source = Image.open(finders.find(BADGE_IMAGE_NAME)).convert("RGB")
        source = source.resize(rendered.size, Image.Resampling.LANCZOS)
        diff = ImageChops.difference(rendered, source).getbbox()
        self.assertIsNotNone(diff)

        left, top, right, bottom = NAME_BOX
        scale_x = OUTPUT_WIDTH / SOURCE_WIDTH
        scale_y = OUTPUT_HEIGHT / SOURCE_HEIGHT
        name_area = (left * scale_x, top * scale_y, right * scale_x, bottom * scale_y)
        self.assertGreaterEqual(diff[0], name_area[0])
        self.assertGreaterEqual(diff[1], name_area[1])
        self.assertLessEqual(diff[2], name_area[2])
        self.assertLessEqual(diff[3], name_area[3])

    def test_preview_uses_small_jpeg_thumbnails(self):
        badge = EventID.objects.create(first_name="Juan", full_name="Juan Dela Cruz")

        preview = self.client.get(reverse("id_preview"))
        thumb_url = reverse("id_badge_thumb", args=[badge.pk])
        self.assertContains(preview, thumb_url)
        self.assertNotContains(
            preview, f'src="{reverse("id_badge_png", args=[badge.pk])}?'
        )

        thumb = self.client.get(thumb_url)
        self.assertEqual(thumb.status_code, 200)
        self.assertEqual(thumb["Content-Type"], "image/jpeg")
        image = Image.open(io.BytesIO(thumb.content))
        self.assertEqual(image.size[0], 480)
        self.assertLess(len(thumb.content), 150_000)

        full = self.client.get(reverse("id_badge_png", args=[badge.pk]))
        self.assertGreater(len(full.content), len(thumb.content))

    def test_badge_png_revalidates_with_etag(self):
        badge = EventID.objects.create(first_name="Juan", full_name="Juan Dela Cruz")
        url = reverse("id_badge_png", args=[badge.pk])

        first = self.client.get(url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first["Cache-Control"], "private, no-cache")
        etag = first["ETag"]
        self.assertTrue(etag)

        cached = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(cached.status_code, 304)
        self.assertEqual(cached.content, b"")
        self.assertEqual(cached["ETag"], etag)

        badge.first_name = "Maria"
        badge.save(update_fields=["first_name"])
        changed = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(changed["ETag"], etag)


class AttendanceManagementTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="day_staff", password="StrongPass123!", is_staff=True
        )
        self.client.force_login(self.staff)

    def test_day_settings_are_seeded_and_toggle_saves_immediately(self):
        self.assertEqual(ConferenceDaySetting.objects.count(), 2)
        self.assertTrue(ConferenceDaySetting.objects.get(day=1).is_open)
        self.assertFalse(ConferenceDaySetting.objects.get(day=2).attendance_enabled)

        page = self.client.get(reverse("admin_days"))
        self.assertNotContains(page, 'type="checkbox"')
        self.assertNotContains(page, "Save day controls")
        self.assertContains(page, 'role="switch"')
        self.assertContains(page, reverse("day_toggle", args=[2]))

        response = self.client.post(
            reverse("day_toggle", args=[2]), {"enabled": "on"}
        )
        self.assertRedirects(response, reverse("admin_days"))
        day2 = ConferenceDaySetting.objects.get(day=2)
        self.assertTrue(day2.attendance_enabled)
        self.assertTrue(day2.is_open)  # The removed registration checkbox is untouched.

        self.client.post(reverse("day_toggle", args=[2]), {"enabled": "off"})
        day2.refresh_from_db()
        self.assertFalse(day2.attendance_enabled)

        self.client.post(reverse("day_toggle", args=[1]), {"enabled": "on"})
        day1 = ConferenceDaySetting.objects.get(day=1)
        self.assertTrue(day1.attendance_enabled)
        self.assertTrue(day1.is_open)

    def test_day_pages_are_staff_only(self):
        self.client.logout()
        response = self.client.get(reverse("admin_days"))
        self.assertRedirects(
            response, f"{reverse('admin_login')}?next={reverse('admin_days')}"
        )
        toggle_url = reverse("day_toggle", args=[1])
        response = self.client.post(toggle_url, {"enabled": "on"})
        self.assertRedirects(response, f"{reverse('admin_login')}?next={toggle_url}")
        get_user_model().objects.create_user(
            username="member", password="StrongPass123!"
        )
        self.client.login(username="member", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("admin_days")).status_code, 302)

    def test_generate_creates_100_unique_six_digit_vouchers(self):
        response = self.client.post(reverse("voucher_generate", args=[1]))
        self.assertRedirects(response, reverse("admin_vouchers", args=[1]))
        vouchers = AttendanceVoucher.objects.filter(day=1)
        self.assertEqual(vouchers.count(), 100)
        codes = list(vouchers.values_list("code", flat=True))
        self.assertEqual(len(set(codes)), 100)
        self.assertTrue(all(len(code) == 6 and code.isdigit() for code in codes))
        self.assertEqual(AttendanceVoucher.objects.filter(day=2).count(), 0)

    def test_generate_again_adds_more_without_duplicates(self):
        self.client.post(reverse("voucher_generate", args=[1]))
        self.client.post(reverse("voucher_generate", args=[1]))
        self.assertEqual(AttendanceVoucher.objects.filter(day=1).count(), 200)
        codes = list(AttendanceVoucher.objects.values_list("code", flat=True))
        self.assertEqual(len(set(codes)), 200)

    def test_clear_removes_one_day_vouchers_and_checkins(self):
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        attendee = get_user_model().objects.create_user(
            username="clear_me", password="YA2026"
        )
        AttendanceVoucher.objects.create(day=1, code="123456")
        AttendanceLog.mark(user=attendee, day=1, code="123456")
        AttendanceVoucher.objects.create(day=2, code="654321")

        page = self.client.get(reverse("admin_vouchers", args=[1]))
        self.assertContains(page, reverse("voucher_clear", args=[1]))
        self.assertContains(page, "Clear vouchers")

        response = self.client.post(reverse("voucher_clear", args=[1]))
        self.assertRedirects(
            response, reverse("admin_vouchers", args=[1]), fetch_redirect_response=False
        )
        self.assertFalse(AttendanceVoucher.objects.filter(day=1).exists())
        self.assertFalse(AttendanceLog.objects.filter(day=1).exists())
        self.assertTrue(AttendanceVoucher.objects.filter(day=2, code="654321").exists())

        page = self.client.get(reverse("admin_vouchers", args=[1]))
        self.assertContains(page, "Cleared 1 voucher(s) and 1 check-in(s)")

    def test_clear_is_staff_only_and_post_only(self):
        clear_url = reverse("voucher_clear", args=[1])

        self.client.logout()
        response = self.client.post(clear_url)
        self.assertRedirects(
            response, f"{reverse('admin_login')}?next={clear_url}"
        )

        get_user_model().objects.create_user(
            username="clear_member", password="StrongPass123!"
        )
        self.client.login(username="clear_member", password="StrongPass123!")
        self.assertEqual(self.client.post(clear_url).status_code, 302)

        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(clear_url).status_code, 405)

    def test_printable_sheet_lists_codes_and_uses_print_grid(self):
        self.client.post(reverse("voucher_generate", args=[2]))
        response = self.client.get(reverse("voucher_sheet", args=[2]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "voucher-page")
        self.assertContains(response, "voucher-slip")
        for code in AttendanceVoucher.objects.filter(day=2).values_list("code", flat=True)[:5]:
            self.assertContains(response, code)
        letter = self.client.get(reverse("voucher_sheet", args=[2]), {"paper": "letter"})
        self.assertContains(letter, "size: letter portrait")

    def test_voucher_pdf_downloads_a4_sheet(self):
        self.client.post(reverse("voucher_generate", args=[1]))
        page = self.client.get(reverse("admin_vouchers", args=[1]))
        self.assertContains(page, reverse("voucher_pdf", args=[1]))
        self.assertContains(page, "Download PDF")

        response = self.client.get(reverse("voucher_pdf", args=[1]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("vouchers_day1_a4.pdf", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertGreater(len(response.content), 1000)

    def test_voucher_pdf_supports_letter_and_revalidates(self):
        self.client.post(reverse("voucher_generate", args=[2]))
        url = reverse("voucher_pdf", args=[2])
        letter = self.client.get(url, {"paper": "letter"})
        self.assertIn("vouchers_day2_letter.pdf", letter["Content-Disposition"])

        cached = self.client.get(
            url, {"paper": "letter"}, HTTP_IF_NONE_MATCH=letter["ETag"]
        )
        self.assertEqual(cached.status_code, 304)

    def test_voucher_pdf_is_staff_only_and_validates_day(self):
        url = reverse("voucher_pdf", args=[1])
        self.client.logout()
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('admin_login')}?next={url}")

        self.client.force_login(self.staff)
        invalid = self.client.get(reverse("voucher_pdf", args=[3]))
        self.assertRedirects(invalid, reverse("admin_days"))

    def test_voucher_is_single_use(self):
        setting = ConferenceDaySetting.objects.get(day=1)
        setting.attendance_enabled = True
        setting.save()
        voucher = AttendanceVoucher.objects.create(day=1, code="123456")
        user1 = get_user_model().objects.create_user(username="one", password="YA2026")
        user2 = get_user_model().objects.create_user(username="two", password="YA2026")

        AttendanceLog.mark(user=user1, day=1, code="123456")
        voucher.refresh_from_db()
        self.assertTrue(voucher.is_used)
        self.assertEqual(voucher.used_by, user1)

        with self.assertRaises(ValidationError):
            AttendanceLog.mark(user=user2, day=1, code="123456")
        self.assertEqual(AttendanceLog.objects.count(), 1)

    def test_voucher_only_works_for_its_day(self):
        for day in (1, 2):
            setting = ConferenceDaySetting.objects.get(day=day)
            setting.attendance_enabled = True
            setting.save()
        AttendanceVoucher.objects.create(day=2, code="654321")
        user = get_user_model().objects.create_user(
            username="day_person", password="YA2026"
        )
        with self.assertRaises(ValidationError):
            AttendanceLog.mark(user=user, day=1, code="654321")
        self.assertFalse(AttendanceLog.objects.exists())

    def test_closed_day_blocks_marking(self):
        AttendanceVoucher.objects.create(day=2, code="999999")
        user = get_user_model().objects.create_user(
            username="closed_user", password="YA2026"
        )
        with self.assertRaises(ValidationError):
            AttendanceLog.mark(user=user, day=2, code="999999")

        setting = ConferenceDaySetting.objects.get(day=2)
        setting.attendance_enabled = True
        setting.save()
        AttendanceLog.mark(user=user, day=2, code="999999")
        self.assertEqual(AttendanceLog.objects.count(), 1)

    def test_attendee_page_enforces_closed_day(self):
        AttendanceVoucher.objects.create(day=2, code="222222")
        attendee = get_user_model().objects.create_user(
            username="attendee2", password="YA2026"
        )
        self.client.logout()
        self.client.force_login(attendee)
        page = self.client.get(reverse("attendance_mark", args=[2]))
        self.assertContains(page, "currently closed")
        self.assertNotContains(page, "Submit attendance")
        self.client.post(reverse("attendance_mark", args=[2]), {"code": "222222"})
        self.assertFalse(AttendanceLog.objects.exists())

    def test_attendee_can_mark_attendance_when_open(self):
        setting = ConferenceDaySetting.objects.get(day=1)
        setting.attendance_enabled = True
        setting.save()
        AttendanceVoucher.objects.create(day=1, code="111111")
        attendee = get_user_model().objects.create_user(
            username="attendee1", password="YA2026"
        )
        self.client.logout()
        self.client.force_login(attendee)
        response = self.client.post(
            reverse("attendance_mark", args=[1]), {"code": "111111"}
        )
        self.assertRedirects(response, reverse("user_dashboard"))
        self.assertTrue(AttendanceLog.objects.filter(user=attendee, day=1).exists())


class UserDashboardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="juan", first_name="Juan", password="YA2026"
        )

    def test_login_redirects_to_user_dashboard(self):
        response = self.client.post(
            reverse("user_login"), {"username": "juan", "password": "YA2026"}
        )
        self.assertRedirects(response, reverse("user_dashboard"))

    def test_login_username_is_case_insensitive(self):
        for username in ("JUAN", "Juan", "jUaN"):
            self.client.logout()
            response = self.client.post(
                reverse("user_login"), {"username": username, "password": "YA2026"}
            )
            self.assertRedirects(response, reverse("user_dashboard"))

        self.client.logout()
        bad = self.client.post(
            reverse("user_login"), {"username": "juan", "password": "wrong"}
        )
        self.assertContains(bad, "Invalid username or password.")

    def test_dashboard_has_no_registration_form(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("user_dashboard"))
        self.assertContains(page, "Welcome, Juan")
        self.assertNotContains(page, "id_full_name")
        self.assertNotContains(page, "Register")

    def test_dashboard_shows_conference_banner(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("user_dashboard"))
        self.assertContains(page, "btb.jpg")
        self.assertContains(page, "Blessed to be a Blessing")

    def test_buttons_only_for_open_unmarked_days(self):
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        self.client.force_login(self.user)
        page = self.client.get(reverse("user_dashboard"))
        self.assertContains(page, "Click this for Day 1 Attendance")
        self.assertNotContains(page, "Click this for Day 2 Attendance")
        self.assertContains(page, "Attendance for Day 2 is not open yet")

    def test_button_hidden_after_attendance_is_recorded(self):
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        AttendanceVoucher.objects.create(day=1, code="303030")
        self.client.force_login(self.user)
        self.client.post(reverse("attendance_mark", args=[1]), {"code": "303030"})

        page = self.client.get(reverse("user_dashboard"))
        self.assertNotContains(page, "Click this for Day 1 Attendance")
        self.assertContains(page, "Your attendance for Day 1 has been recorded")

    def test_voucher_success_confirms_on_dashboard(self):
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        AttendanceVoucher.objects.create(day=1, code="404040")
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("attendance_mark", args=[1]), {"code": "404040"}, follow=True
        )
        self.assertContains(response, "Day 1 attendance recorded successfully")
        self.assertContains(response, "404040")
        self.assertTrue(AttendanceLog.objects.filter(user=self.user, day=1).exists())

    def test_invalid_and_wrong_day_codes_show_dashboard_errors(self):
        ConferenceDaySetting.objects.filter(day__in=[1, 2]).update(
            attendance_enabled=True
        )
        AttendanceVoucher.objects.create(day=1, code="505050")
        self.client.force_login(self.user)

        wrong_day = self.client.post(
            reverse("attendance_mark", args=[2]), {"code": "505050"}, follow=True
        )
        self.assertContains(wrong_day, "This voucher is not valid for the selected day")
        self.assertFalse(AttendanceLog.objects.exists())

        bad_format = self.client.post(
            reverse("attendance_mark", args=[1]), {"code": "123"}, follow=True
        )
        self.assertContains(bad_format, "Enter a valid 6-digit voucher code")
        self.assertFalse(AttendanceLog.objects.exists())

    def test_authenticated_user_is_redirected_from_registration_form(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("register_day1"))
        self.assertRedirects(response, reverse("user_dashboard"))


class WalkInFlowTests(TestCase):
    def test_form_creates_account_and_redirects_to_login(self):
        response = self.client.post(
            reverse("walk_in_register"),
            {"full_name": "Juan Dela Cruz", "zone_congregation": "Zone 1"},
            follow=True,
        )
        self.assertEqual(response.redirect_chain[-1][0], reverse("user_login"))
        self.assertContains(response, "juan")
        self.assertContains(response, "YA2026")

        User = get_user_model()
        user = User.objects.get(username="juan")
        self.assertEqual(user.first_name, "Juan")
        self.assertTrue(user.check_password("YA2026"))

        profile = AttendeeProfile.objects.get(user=user)
        self.assertEqual(profile.full_name, "Juan Dela Cruz")
        self.assertEqual(profile.zone_congregation, "Zone 1")
        self.assertTrue(profile.is_walk_in)

    def test_duplicate_submission_reuses_existing_account(self):
        User = get_user_model()
        self.client.post(
            reverse("walk_in_register"),
            {"full_name": "Juan Dela Cruz", "zone_congregation": "Zone 1"},
        )
        self.client.post(
            reverse("walk_in_register"),
            {"full_name": "Juan Dela Cruz", "zone_congregation": "Zone 1"},
        )

        self.assertEqual(User.objects.filter(username="juan").count(), 1)
        self.assertEqual(AttendeeProfile.objects.count(), 1)
        self.assertTrue(User.objects.get(username="juan").check_password("YA2026"))

        login_page = self.client.get(reverse("user_login"))
        self.assertContains(login_page, "already exists")

    def test_duplicate_first_name_gets_a_suffix(self):
        get_user_model().objects.create_user(username="juan", password="YA2026")
        response = self.client.post(
            reverse("walk_in_register"),
            {"full_name": "Juan Santos", "zone_congregation": "Zone 2"},
        )
        self.assertRedirects(response, reverse("user_login"))
        self.assertTrue(
            AttendeeProfile.objects.filter(user__username="juan2").exists()
        )

    def test_walk_in_can_log_in_and_mark_attendance(self):
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        AttendanceVoucher.objects.create(day=1, code="606060")

        self.client.post(
            reverse("walk_in_register"),
            {"full_name": "Maria Santos", "zone_congregation": "Zone 3"},
        )
        login = self.client.post(
            reverse("user_login"), {"username": "maria", "password": "YA2026"}
        )
        self.assertRedirects(login, reverse("user_dashboard"))

        response = self.client.post(
            reverse("attendance_mark", args=[1]), {"code": "606060"}, follow=True
        )
        self.assertContains(response, "Day 1 attendance recorded successfully")
        user = get_user_model().objects.get(username="maria")
        self.assertTrue(AttendanceLog.objects.filter(user=user, day=1).exists())

    def test_form_requires_both_fields(self):
        response = self.client.post(
            reverse("walk_in_register"), {"full_name": "Ana Santos"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("zone_congregation", response.context["form"].errors)
        self.assertFalse(get_user_model().objects.exists())


class StaffAttendanceMonitoringTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="monitor", password="StrongPass123!", is_staff=True
        )
        self.client.force_login(self.staff)

    def test_dashboard_counts_and_attendee_pages_show_checkin_details(self):
        attendee = get_user_model().objects.create_user(
            username="uniqueuser", first_name="Unique", password="YA2026"
        )
        AttendeeProfile.objects.create(
            user=attendee,
            full_name="Unique Attendee",
            zone_congregation="Unique Zone",
        )
        ConferenceDaySetting.objects.filter(day__in=[1, 2]).update(
            attendance_enabled=True
        )
        AttendanceVoucher.objects.create(day=1, code="111111")
        AttendanceVoucher.objects.create(day=2, code="222222")
        AttendanceLog.mark(user=attendee, day=1, code="111111")
        AttendanceLog.mark(user=attendee, day=2, code="222222")

        dashboard = self.client.get(reverse("admin_dashboard"))
        self.assertContains(dashboard, "Day 1 Attendees")
        self.assertContains(dashboard, "Day 2 Attendees")
        self.assertContains(dashboard, "1 checked in")
        self.assertNotContains(dashboard, "Live Attendance")

        day1 = self.client.get(reverse("attendee_list", args=["day1"]))
        self.assertContains(day1, "uniqueuser")
        self.assertContains(day1, "(Unique)")
        self.assertContains(day1, "Unique Attendee")
        self.assertContains(day1, "Unique Zone")
        self.assertContains(day1, "111111")

        day2 = self.client.get(reverse("attendee_list", args=["day2"]))
        self.assertContains(day2, "222222")

    def test_uploaded_account_gets_full_name_and_zone_profile(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Full Name", "Zone / Congregation", "Gmail"])
        sheet.append(["Juan Dela Cruz", "Zone 9", "juan9@gmail.com"])
        buffer = io.BytesIO()
        workbook.save(buffer)
        buffer.seek(0)
        upload = SimpleUploadedFile(
            "applicants.xlsx",
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.client.post(reverse("id_generator"), {"spreadsheet": upload})

        profile = AttendeeProfile.objects.get(user__username="juan")
        self.assertEqual(profile.full_name, "Juan Dela Cruz")
        self.assertEqual(profile.zone_congregation, "Zone 9")
        self.assertFalse(profile.is_walk_in)


class HardenedAttendanceErrorTests(TestCase):
    def setUp(self):
        ConferenceDaySetting.objects.filter(day__in=[1, 2]).update(
            attendance_enabled=True
        )
        self.user = get_user_model().objects.create_user(
            username="edgeuser", first_name="Edge", password="YA2026"
        )
        self.client.force_login(self.user)

    def test_used_voucher_shows_friendly_error(self):
        other = get_user_model().objects.create_user(
            username="otheruser", password="YA2026"
        )
        AttendanceVoucher.objects.create(day=1, code="700001")
        AttendanceLog.mark(user=other, day=1, code="700001")

        response = self.client.post(
            reverse("attendance_mark", args=[1]), {"code": "700001"}, follow=True
        )
        self.assertContains(response, "already been used by another attendee")
        self.assertFalse(AttendanceLog.objects.filter(user=self.user).exists())

    def test_already_attended_day_shows_friendly_error(self):
        AttendanceVoucher.objects.create(day=1, code="700002")
        AttendanceVoucher.objects.create(day=1, code="700003")
        AttendanceLog.mark(user=self.user, day=1, code="700002")

        response = self.client.post(
            reverse("attendance_mark", args=[1]), {"code": "700003"}, follow=True
        )
        self.assertContains(response, "Your attendance for Day 1 has already been recorded")
        self.assertEqual(AttendanceLog.objects.filter(user=self.user, day=1).count(), 1)
        self.assertFalse(AttendanceVoucher.objects.get(code="700003").is_used)

    def test_invalid_day_shows_friendly_error(self):
        response = self.client.post(
            reverse("attendance_mark", args=[3]), {"code": "700004"}, follow=True
        )
        self.assertContains(response, "Invalid attendance day")

    def test_closed_day_shows_friendly_error(self):
        ConferenceDaySetting.objects.filter(day=2).update(attendance_enabled=False)
        AttendanceVoucher.objects.create(day=2, code="700005")

        response = self.client.post(
            reverse("attendance_mark", args=[2]), {"code": "700005"}, follow=True
        )
        self.assertContains(response, "Attendance for Day 2 is currently closed")
        self.assertFalse(AttendanceLog.objects.exists())


class AccountManagerTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="boss", password="StrongPass123!", is_staff=True
        )
        self.client.force_login(self.staff)

    @staticmethod
    def add_attendee(username, full_name, zone="Zone 1"):
        user = get_user_model().objects.create_user(
            username=username,
            password="YA2026",
            first_name=username.capitalize(),
        )
        AttendeeProfile.objects.create(
            user=user, full_name=full_name, zone_congregation=zone
        )
        return user

    def test_dashboard_has_account_management_card(self):
        dashboard = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(dashboard.context["account_count"], 0)
        self.assertContains(dashboard, "Account Management")
        self.assertContains(dashboard, reverse("account_manager"))

    def test_account_manager_is_staff_only(self):
        self.client.logout()
        response = self.client.get(reverse("account_manager"))
        self.assertRedirects(
            response, f"{reverse('admin_login')}?next={reverse('account_manager')}"
        )
        member = get_user_model().objects.create_user(
            username="member", password="YA2026"
        )
        self.client.login(username="member", password="YA2026")
        self.assertEqual(self.client.get(reverse("account_manager")).status_code, 302)
        self.assertEqual(
            self.client.post(
                reverse("account_reset_password", args=[member.pk])
            ).status_code,
            302,
        )
        self.assertEqual(
            self.client.post(reverse("account_delete", args=[member.pk])).status_code,
            302,
        )

    def test_list_and_search_accounts(self):
        self.add_attendee("juan", "Juan Dela Cruz", "Zone 9")
        self.add_attendee("maria", "Maria Santos", "Zone 3")

        page = self.client.get(reverse("account_manager"))
        self.assertEqual(page.context["count"], 2)
        self.assertContains(page, "Juan Dela Cruz")
        self.assertContains(page, "Zone 9")
        self.assertNotContains(page, "<strong>boss</strong>")

        filtered = self.client.get(reverse("account_manager"), {"q": "Zone 3"})
        self.assertEqual(filtered.context["count"], 1)
        self.assertContains(filtered, "Maria Santos")
        self.assertNotContains(filtered, "Juan Dela Cruz")

    def test_add_account_creates_user_and_profile(self):
        response = self.client.post(
            reverse("account_manager"),
            {
                "username": "pedro",
                "full_name": "Pedro Cruz",
                "zone_congregation": "Zone 4",
                "email": "pedro@example.com",
            },
        )
        self.assertRedirects(response, reverse("account_manager"))

        user = get_user_model().objects.get(username="pedro")
        self.assertTrue(user.check_password("YA2026"))
        self.assertEqual(user.first_name, "Pedro")
        self.assertEqual(user.email, "pedro@example.com")
        self.assertFalse(user.is_staff)
        self.assertEqual(user.attendee_profile.full_name, "Pedro Cruz")
        self.assertEqual(user.attendee_profile.zone_congregation, "Zone 4")

    def test_add_account_rejects_duplicate_username(self):
        self.add_attendee("juan", "Juan Cruz")
        response = self.client.post(
            reverse("account_manager"),
            {
                "username": "JUAN",
                "full_name": "Another Juan",
                "zone_congregation": "Zone 1",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already taken")
        self.assertEqual(get_user_model().objects.filter(username__iexact="juan").count(), 1)

    def test_reset_password_and_delete_account(self):
        user = self.add_attendee("ana", "Ana Santos")
        user.set_password("OldPass123!")
        user.save()

        self.client.post(reverse("account_reset_password", args=[user.pk]))
        user.refresh_from_db()
        self.assertTrue(user.check_password("YA2026"))

        self.client.post(reverse("account_delete", args=[user.pk]))
        self.assertFalse(get_user_model().objects.filter(pk=user.pk).exists())

    def test_cannot_delete_staff_or_account_with_attendance(self):
        response = self.client.post(reverse("account_delete", args=[self.staff.pk]))
        self.assertEqual(response.status_code, 404)

        user = self.add_attendee("vince", "Vince Valdez")
        ConferenceDaySetting.objects.filter(day=1).update(attendance_enabled=True)
        AttendanceVoucher.objects.create(day=1, code="810001")
        AttendanceLog.mark(user=user, day=1, code="810001")

        response = self.client.post(
            reverse("account_delete", args=[user.pk]), follow=True
        )
        self.assertContains(response, "Cannot delete vince")
        self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())

    def test_edit_account_updates_user_and_profile(self):
        user = self.add_attendee("juan", "Juan Dela Cruz", "Zone 1")
        url = reverse("account_edit", args=[user.pk])

        page = self.client.get(url)
        self.assertContains(page, "Edit account")
        self.assertContains(page, "juan")

        response = self.client.post(url, {
            "username": "juanito",
            "first_name": "Juanito",
            "full_name": "Juanito Dela Cruz",
            "zone_congregation": "Zone 9",
            "email": "juanito@example.com",
        })
        self.assertRedirects(response, reverse("account_manager"))

        user.refresh_from_db()
        profile = AttendeeProfile.objects.get(user=user)
        self.assertEqual(user.username, "juanito")
        self.assertEqual(user.first_name, "Juanito")
        self.assertEqual(user.email, "juanito@example.com")
        self.assertEqual(profile.full_name, "Juanito Dela Cruz")
        self.assertEqual(profile.zone_congregation, "Zone 9")

    def test_edit_account_rejects_duplicate_username_but_allows_own(self):
        juan = self.add_attendee("juan", "Juan Dela Cruz")
        self.add_attendee("maria", "Maria Santos")
        url = reverse("account_edit", args=[juan.pk])

        dup = self.client.post(url, {
            "username": "MARIA",
            "first_name": "Juan",
            "full_name": "Juan Dela Cruz",
            "zone_congregation": "Zone 1",
            "email": "",
        })
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, "That username is already taken.")

        own = self.client.post(url, {
            "username": "JUAN",
            "first_name": "Juan",
            "full_name": "Juan Dela Cruz",
            "zone_congregation": "Zone 1",
            "email": "",
        })
        self.assertRedirects(own, reverse("account_manager"))
        juan.refresh_from_db()
        self.assertEqual(juan.username, "JUAN")

    def test_edit_account_creates_profile_if_missing(self):
        user = get_user_model().objects.create_user(
            username="noprofile", password="YA2026", first_name="No"
        )
        response = self.client.post(reverse("account_edit", args=[user.pk]), {
            "username": "noprofile",
            "first_name": "Noel",
            "full_name": "Noel Santos",
            "zone_congregation": "Zone 2",
            "email": "",
        })
        self.assertRedirects(response, reverse("account_manager"))
        profile = AttendeeProfile.objects.get(user=user)
        self.assertEqual(profile.full_name, "Noel Santos")
        self.assertEqual(profile.zone_congregation, "Zone 2")

    def test_account_edit_is_staff_only(self):
        member = self.add_attendee("member2", "Member Two")
        self.client.logout()
        response = self.client.get(reverse("account_edit", args=[member.pk]))
        self.assertRedirects(
            response, f"{reverse('admin_login')}?next={reverse('account_edit', args=[member.pk])}"
        )

    @staticmethod
    def make_spreadsheet(rows):
        workbook = Workbook()
        sheet = workbook.active
        for row in rows:
            sheet.append(row)
        buffer = io.BytesIO()
        workbook.save(buffer)
        buffer.seek(0)
        return SimpleUploadedFile(
            "attendees.xlsx",
            buffer.getvalue(),
            content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )

    def import_spreadsheet(self, rows):
        return self.client.post(
            reverse("account_manager"),
            {
                "action": "import",
                "spreadsheet": self.make_spreadsheet(rows),
            },
        )

    def test_account_manager_shows_import_form(self):
        page = self.client.get(reverse("account_manager"))
        self.assertContains(page, "Import attendee spreadsheet")
        self.assertContains(page, 'name="action" value="import"')
        self.assertContains(page, "enctype=\"multipart/form-data\"")

    def test_import_creates_one_account_per_attendee(self):
        response = self.client.post(
            reverse("account_manager"),
            {
                "action": "import",
                "spreadsheet": self.make_spreadsheet([
                    ["Full Name", "Gmail", "Zone / Congregation"],
                    ["Juan Dela Cruz", "juan@gmail.com", "Zone 1"],
                    ["Maria Santos", "maria@gmail.com", "Zone 2"],
                    ["Pedro Reyes", "pedro@gmail.com", "Zone 3"],
                ]),
            },
            follow=True,
        )
        self.assertEqual(response.redirect_chain[-1][0], reverse("account_manager"))
        self.assertContains(response, "Imported 3 attendee(s)")

        accounts = get_user_model().objects.filter(is_staff=False).order_by("username")
        self.assertEqual(accounts.count(), 3)
        self.assertEqual(
            list(accounts.values_list("first_name", flat=True)),
            ["Juan", "Maria", "Pedro"],
        )
        page = self.client.get(reverse("account_manager"))
        self.assertEqual(page.context["count"], 3)

    def test_shared_email_gets_one_account_per_person(self):
        # Regression: matching only by email merged relatives into one account,
        # so three IDs produced one account with the last person's name.
        self.import_spreadsheet([
            ["Full Name", "Gmail"],
            ["Juan Dela Cruz", "family@gmail.com"],
            ["Maria Dela Cruz", "family@gmail.com"],
            ["Pedro Dela Cruz", "family@gmail.com"],
        ])

        accounts = get_user_model().objects.filter(is_staff=False)
        self.assertEqual(accounts.count(), 3)
        self.assertEqual(
            set(accounts.values_list("first_name", flat=True)),
            {"Juan", "Maria", "Pedro"},
        )
        self.assertEqual(
            set(accounts.values_list("attendee_profile__full_name", flat=True)),
            {"Juan Dela Cruz", "Maria Dela Cruz", "Pedro Dela Cruz"},
        )

    def test_imported_account_count_matches_generated_ids(self):
        rows = [
            ["Full Name", "Gmail"],
            ["Juan Dela Cruz", "family@gmail.com"],
            ["Maria Dela Cruz", "family@gmail.com"],
            ["Pedro Dela Cruz", "family@gmail.com"],
        ]
        self.client.post(
            reverse("id_generator"),
            {"spreadsheet": self.make_spreadsheet(rows)},
        )
        self.assertEqual(EventID.objects.count(), 3)
        self.assertEqual(
            get_user_model().objects.filter(is_staff=False).count(), 3
        )

    def test_reimport_does_not_duplicate_accounts(self):
        rows = [
            ["Full Name", "Gmail"],
            ["Juan Dela Cruz", "juan@gmail.com"],
            ["Maria Santos", "maria@gmail.com"],
        ]
        self.import_spreadsheet(rows)
        self.import_spreadsheet(rows)

        self.assertEqual(
            get_user_model().objects.filter(is_staff=False).count(), 2
        )

    def test_import_supports_separate_first_and_last_name_columns(self):
        self.import_spreadsheet([
            ["Last Name", "First Name", "Gmail"],
            ["Dela Cruz", "Juan", "juan@gmail.com"],
            ["Santos", "Maria", "maria@gmail.com"],
        ])

        accounts = get_user_model().objects.filter(is_staff=False).order_by("username")
        self.assertEqual(
            list(accounts.values_list("first_name", flat=True)), ["Juan", "Maria"]
        )
        self.assertEqual(
            list(accounts.values_list("attendee_profile__full_name", flat=True)),
            ["Juan Dela Cruz", "Maria Santos"],
        )

    def test_import_normalizes_all_caps_names(self):
        self.import_spreadsheet([
            ["Full Name", "Gmail"],
            ["DELA CRUZ, JUAN", "juan@gmail.com"],
        ])

        account = get_user_model().objects.get(username="juan")
        self.assertEqual(account.first_name, "Juan")


class CertificateTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="cert_staff", password="StrongPass123!", is_staff=True
        )
        self.client.force_login(self.staff)
        ConferenceDaySetting.objects.filter(day__in=[1, 2]).update(
            attendance_enabled=True
        )
        self._next_code = 910000

    def make_attendee(self, username, full_name, zone="Zone 1"):
        user = get_user_model().objects.create_user(
            username=username,
            password="YA2026",
            first_name=full_name.split()[0],
        )
        AttendeeProfile.objects.create(
            user=user, full_name=full_name, zone_congregation=zone
        )
        return user

    def mark_day(self, user, day):
        self._next_code += 1
        voucher = AttendanceVoucher.objects.create(
            day=day, code=str(self._next_code)
        )
        AttendanceLog.objects.create(user=user, day=day, voucher=voucher)

    def mark_both(self, user):
        self.mark_day(user, 1)
        self.mark_day(user, 2)

    def test_list_shows_only_attendees_who_completed_both_days(self):
        both = self.make_attendee("both", "Juan Dela Cruz", "Zone 1")
        day_one = self.make_attendee("dayone", "Maria Santos", "Zone 2")
        day_two = self.make_attendee("daytwo", "Pedro Reyes", "Zone 3")
        self.mark_both(both)
        self.mark_day(day_one, 1)
        self.mark_day(day_two, 2)

        page = self.client.get(reverse("certificate_list"))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context["count"], 1)
        self.assertEqual(page.context["attendees"][0]["user_id"], both.pk)
        self.assertContains(page, "Juan Dela Cruz")
        self.assertContains(page, "Zone 1")
        self.assertContains(page, "Add a certificate by name")
        self.assertContains(page, reverse("certificate_manual"))
        self.assertNotContains(page, "Maria Santos")
        self.assertNotContains(page, "Pedro Reyes")

    def test_certificate_pages_are_staff_only(self):
        attendee = self.make_attendee("member", "Member Name")
        self.mark_both(attendee)
        self.client.logout()

        list_url = reverse("certificate_list")
        self.assertRedirects(
            self.client.get(list_url),
            f"{reverse('admin_login')}?next={list_url}",
        )

        png_url = reverse("certificate_png", args=[attendee.pk])
        self.assertRedirects(
            self.client.get(png_url),
            f"{reverse('admin_login')}?next={png_url}",
        )

        get_user_model().objects.create_user(
            username="plain_member", password="YA2026"
        )
        self.client.login(username="plain_member", password="YA2026")
        self.assertEqual(self.client.get(list_url).status_code, 302)
        self.assertEqual(self.client.get(png_url).status_code, 302)

    def test_incomplete_attendee_has_no_certificate(self):
        attendee = self.make_attendee("halfway", "Halfway Attendee")
        self.mark_day(attendee, 1)

        self.assertEqual(
            self.client.get(
                reverse("certificate_png", args=[attendee.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("certificate_pdf", args=[attendee.pk])
            ).status_code,
            404,
        )

    def test_png_draws_full_name_only_inside_name_box(self):
        attendee = self.make_attendee("juan", "Juan Dela Cruz", "Zone 1")
        self.mark_both(attendee)

        response = self.client.get(
            reverse("certificate_png", args=[attendee.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertTrue(response.content.startswith(b"\x89PNG"))
        self.assertIn("certificate_juan.png", response["Content-Disposition"])

        rendered = Image.open(io.BytesIO(response.content)).convert("RGB")
        source = Image.open(finders.find(CERTIFICATE_IMAGE_NAME)).convert("RGB")
        self.assertEqual(rendered.size, source.size)

        diff = ImageChops.difference(rendered, source).getbbox()
        self.assertIsNotNone(diff)
        scale_x = rendered.size[0] / 1491
        scale_y = rendered.size[1] / 1055
        left, top, right, bottom = CERTIFICATE_NAME_BOX
        self.assertGreaterEqual(diff[0], left * scale_x)
        self.assertGreaterEqual(diff[1], top * scale_y)
        self.assertLessEqual(diff[2], right * scale_x)
        self.assertLessEqual(diff[3], bottom * scale_y)

    def test_long_full_name_fits_inside_name_box(self):
        attendee = self.make_attendee(
            "longname", "Maria Consuelo De La Cruz Santos", "Zone 9"
        )
        self.mark_both(attendee)

        rendered = Image.open(
            io.BytesIO(render_certificate_png(attendee))
        ).convert("RGB")
        source = Image.open(finders.find(CERTIFICATE_IMAGE_NAME)).convert("RGB")
        diff = ImageChops.difference(rendered, source).getbbox()
        self.assertIsNotNone(diff)
        scale_x = rendered.size[0] / 1491
        scale_y = rendered.size[1] / 1055
        left, top, right, bottom = CERTIFICATE_NAME_BOX
        self.assertGreaterEqual(diff[0], left * scale_x)
        self.assertGreaterEqual(diff[1], top * scale_y)
        self.assertLessEqual(diff[2], right * scale_x)
        self.assertLessEqual(diff[3], bottom * scale_y)

    def test_pdf_endpoint_returns_a4_landscape_pdf(self):
        attendee = self.make_attendee("pdfuser", "Ana Santos", "Zone 4")
        self.mark_both(attendee)

        response = self.client.get(
            reverse("certificate_pdf", args=[attendee.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn(
            "attachment;", response["Content-Disposition"]
        )
        self.assertIn("certificate_pdfuser.pdf", response["Content-Disposition"])
        self.assertTrue(render_certificate_pdf(attendee).startswith(b"%PDF"))

    def test_print_page_lists_completed_attendees_and_uses_landscape(self):
        both = self.make_attendee("printme", "Juan Dela Cruz")
        incomplete = self.make_attendee("noprint", "Maria Santos")
        self.mark_both(both)
        self.mark_day(incomplete, 1)

        page = self.client.get(reverse("certificate_print"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "A4 landscape")
        self.assertContains(page, "Juan Dela Cruz")
        self.assertContains(
            page, reverse("certificate_image", args=[both.pk])
        )
        self.assertNotContains(
            page, reverse("certificate_image", args=[incomplete.pk])
        )

    def test_print_one_attendee_with_user_parameter(self):
        first = self.make_attendee("first", "Juan Dela Cruz")
        second = self.make_attendee("second", "Maria Santos")
        self.mark_both(first)
        self.mark_both(second)

        page = self.client.get(
            reverse("certificate_print"), {"user": first.pk}
        )
        self.assertContains(page, "Juan Dela Cruz")
        self.assertNotContains(page, "Maria Santos")

    def test_name_falls_back_to_user_name_without_profile(self):
        user = get_user_model().objects.create_user(
            username="noprofile",
            password="YA2026",
            first_name="Ana",
            last_name="Cruz",
        )
        self.mark_both(user)

        self.assertEqual(certificate_display_name(user), "Ana Cruz")
        page = self.client.get(reverse("certificate_list"))
        self.assertContains(page, "Ana Cruz")

    def test_certificate_png_revalidates_with_etag(self):
        attendee = self.make_attendee("etag", "Etag Person")
        self.mark_both(attendee)
        url = reverse("certificate_png", args=[attendee.pk])

        first = self.client.get(url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first["Cache-Control"], "private, no-cache")
        etag = first["ETag"]
        self.assertTrue(etag)

        cached = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(cached.status_code, 304)
        self.assertEqual(cached.content, b"")
        self.assertEqual(cached["ETag"], etag)

        AttendeeProfile.objects.filter(user=attendee).update(
            full_name="Renamed Person"
        )
        changed = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(changed["ETag"], etag)

    def test_print_sheet_uses_print_quality_jpeg(self):
        attendee = self.make_attendee("printjpg", "Print Jpeg")
        self.mark_both(attendee)

        response = self.client.get(
            reverse("certificate_image", args=[attendee.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertTrue(response.content.startswith(b"\xff\xd8\xff"))
        png = self.client.get(reverse("certificate_png", args=[attendee.pk]))
        self.assertLess(len(response.content), len(png.content))

    def test_manual_certificate_page_is_staff_only(self):
        self.client.logout()
        url = reverse("certificate_manual")
        self.assertRedirects(
            self.client.get(url), f"{reverse('admin_login')}?next={url}"
        )

        png_url = reverse("certificate_manual_png")
        self.assertRedirects(
            self.client.get(png_url), f"{reverse('admin_login')}?next={png_url}"
        )

    def test_manual_certificate_previews_and_normalizes_name(self):
        page = self.client.get(
            reverse("certificate_manual"), {"full_name": "JUAN   DELA CRUZ"}
        )
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Juan Dela Cruz")
        self.assertContains(page, "Download PNG")
        self.assertContains(page, "Download PDF")
        self.assertContains(page, reverse("certificate_manual_png"))
        self.assertContains(page, reverse("certificate_manual_pdf"))

    def test_manual_certificate_png_and_pdf_download(self):
        url = reverse("certificate_manual_png")
        name = "Guest Speaker"

        preview = self.client.get(url, {"full_name": name})
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview["Content-Type"], "image/png")
        self.assertIn("inline", preview["Content-Disposition"])
        self.assertIn(
            "certificate_guest-speaker.png", preview["Content-Disposition"]
        )
        self.assertTrue(preview.content.startswith(b"\x89PNG"))

        download = self.client.get(url, {"full_name": name, "download": "1"})
        self.assertIn("attachment", download["Content-Disposition"])

        cached = self.client.get(
            url, {"full_name": name}, HTTP_IF_NONE_MATCH=preview["ETag"]
        )
        self.assertEqual(cached.status_code, 304)

        pdf = self.client.get(
            reverse("certificate_manual_pdf"), {"full_name": name}
        )
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertIn(
            "certificate_guest-speaker.pdf", pdf["Content-Disposition"]
        )

    def test_manual_certificate_requires_a_name(self):
        page = self.client.get(
            reverse("certificate_manual"), {"full_name": "   "}
        )
        self.assertContains(page, "Enter a name to print on the certificate.")

        empty = self.client.get(reverse("certificate_manual_png"))
        self.assertRedirects(empty, reverse("certificate_manual"))
        blank = self.client.get(
            reverse("certificate_manual_pdf"), {"full_name": "  "}
        )
        self.assertRedirects(blank, reverse("certificate_manual"))

    def test_manual_certificate_draws_name_inside_name_box(self):
        response = self.client.get(
            reverse("certificate_manual_png"), {"full_name": "Manual Person"}
        )
        rendered = Image.open(io.BytesIO(response.content)).convert("RGB")
        source = Image.open(finders.find(CERTIFICATE_IMAGE_NAME)).convert("RGB")
        diff = ImageChops.difference(rendered, source).getbbox()
        self.assertIsNotNone(diff)

        scale_x = rendered.size[0] / 1491
        scale_y = rendered.size[1] / 1055
        left, top, right, bottom = CERTIFICATE_NAME_BOX
        self.assertGreaterEqual(diff[0], left * scale_x)
        self.assertGreaterEqual(diff[1], top * scale_y)
        self.assertLessEqual(diff[2], right * scale_x)
        self.assertLessEqual(diff[3], bottom * scale_y)

    def test_admin_dashboard_and_django_admin_link_to_certificates(self):
        dashboard = self.client.get(reverse("admin_dashboard"))
        self.assertContains(dashboard, reverse("certificate_list"))

        self.staff.is_superuser = True
        self.staff.save(update_fields=["is_superuser"])
        admin_index = self.client.get(reverse("admin:index"))
        self.assertContains(admin_index, reverse("certificate_list"))
