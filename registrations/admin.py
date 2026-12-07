from django.contrib import admin
from .models import (
    AttendanceLog,
    AttendanceVoucher,
    AttendeeProfile,
    ConferenceDaySetting,
    ConferenceRegistration,
    EventID,
)

admin.site.site_header = "JESUS TOUCH — Conference Administration"
admin.site.site_title = "Conference Admin"
admin.site.index_title = "Blessed to Be a Blessing"
admin.site.index_template = "admin/custom_index.html"

@admin.register(ConferenceRegistration)
class ConferenceRegistrationAdmin(admin.ModelAdmin):
    list_display = ("full_name", "zone_congregation", "day", "payment_status", "payment_method", "created_at")
    list_filter = ("day", "payment_status", "payment_method", "created_at")
    search_fields = ("full_name", "zone_congregation")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)


@admin.register(EventID)
class EventIDAdmin(admin.ModelAdmin):
    list_display = ("badge_number", "first_name", "email", "source_file", "created_at")
    search_fields = ("first_name", "full_name", "email", "source_file")
    readonly_fields = ("created_at",)
    ordering = ("id",)


@admin.register(ConferenceDaySetting)
class ConferenceDaySettingAdmin(admin.ModelAdmin):
    list_display = ("day", "is_open", "attendance_enabled", "updated_at")
    list_editable = ("is_open", "attendance_enabled")
    ordering = ("day",)


@admin.register(AttendanceVoucher)
class AttendanceVoucherAdmin(admin.ModelAdmin):
    list_display = ("code", "day", "is_used", "used_by", "used_at", "created_at")
    list_filter = ("day", "is_used")
    search_fields = ("code", "used_by__username")
    readonly_fields = ("created_at",)
    ordering = ("day", "code")


@admin.register(AttendanceLog)
class AttendanceLogAdmin(admin.ModelAdmin):
    list_display = ("user", "day", "voucher", "marked_at")
    list_filter = ("day", "marked_at")
    search_fields = ("user__username", "user__email", "voucher__code")
    readonly_fields = ("marked_at",)
    ordering = ("-marked_at",)


@admin.register(AttendeeProfile)
class AttendeeProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "zone_congregation", "is_walk_in", "user")
    list_filter = ("is_walk_in",)
    search_fields = ("full_name", "zone_congregation", "user__username")
