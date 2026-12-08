from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from registrations import views

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", views.home, name="home"),
    path("register/day-1/", views.register_day1, name="register_day1"),
    path("register/day-2/", views.register_day2, name="register_day2"),
    path("registration/success/", views.registration_success, name="registration_success"),
    path("register/walk-in/", views.walk_in_register, name="walk_in_register"),
    path("staff/login/", views.admin_login, name="admin_login"),
    path("staff/logout/", views.admin_logout, name="admin_logout"),
    path("staff/dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("staff/accounts/", views.account_manager, name="account_manager"),
    path("staff/accounts/<int:pk>/edit/", views.account_edit, name="account_edit"),
    path("staff/accounts/<int:pk>/password/", views.account_reset_password, name="account_reset_password"),
    path("staff/accounts/<int:pk>/delete/", views.account_delete, name="account_delete"),
    path("staff/attendees/<str:day>/", views.attendee_list, name="attendee_list"),
    path("staff/export/<str:day>/", views.export_attendees, name="export_attendees"),
    path("staff/certificates/", views.certificate_list, name="certificate_list"),
    path("staff/certificates/manual/", views.certificate_manual, name="certificate_manual"),
    path("staff/certificates/manual/png/", views.certificate_manual_png, name="certificate_manual_png"),
    path("staff/certificates/manual/pdf/", views.certificate_manual_pdf, name="certificate_manual_pdf"),
    path("staff/certificates/print/", views.certificate_print, name="certificate_print"),
    path("staff/certificates/<int:pk>/png/", views.certificate_png, name="certificate_png"),
    path("staff/certificates/<int:pk>/image/", views.certificate_image, name="certificate_image"),
    path("staff/certificates/<int:pk>/pdf/", views.certificate_pdf, name="certificate_pdf"),
    path("staff/ids/", views.id_generator, name="id_generator"),
    path("staff/ids/add/", views.id_add, name="id_add"),
    path("staff/ids/preview/", views.id_preview, name="id_preview"),
    path("staff/ids/print/", views.id_print, name="id_print"),
    path("staff/ids/download/", views.id_badges_zip, name="id_badges_zip"),
    path("staff/ids/clear/", views.id_clear, name="id_clear"),
    path("staff/ids/<int:pk>/edit/", views.id_edit, name="id_edit"),
    path("staff/ids/<int:pk>/png/", views.id_badge_png, name="id_badge_png"),
    path("staff/ids/<int:pk>/thumb/", views.id_badge_thumb, name="id_badge_thumb"),
    path("staff/days/", views.admin_days, name="admin_days"),
    path("staff/days/<int:day>/toggle/", views.day_toggle, name="day_toggle"),
    path("staff/days/<int:day>/vouchers/", views.admin_vouchers, name="admin_vouchers"),
    path("staff/days/<int:day>/vouchers/generate/", views.voucher_generate, name="voucher_generate"),
    path("staff/days/<int:day>/vouchers/clear/", views.voucher_clear, name="voucher_clear"),
    path("staff/days/<int:day>/vouchers/print/", views.voucher_sheet, name="voucher_sheet"),
    path("staff/days/<int:day>/vouchers/pdf/", views.voucher_pdf, name="voucher_pdf"),
    path("login/", views.user_login, name="user_login"),
    path("attendance/login/", views.user_login, name="attendance_login"),
    path("dashboard/", views.user_dashboard, name="user_dashboard"),
    path("logout/", views.user_logout, name="user_logout"),
    path("attendance/<int:day>/", views.attendance_mark, name="attendance_mark"),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
