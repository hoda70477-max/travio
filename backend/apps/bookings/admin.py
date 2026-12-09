from django.contrib import admin

from .models import Booking, BookingPassenger, BookingSegment, BookingStatusHistory


class SegmentInline(admin.TabularInline):
    model = BookingSegment
    extra = 0


class PassengerInline(admin.TabularInline):
    model = BookingPassenger
    extra = 0
    readonly_fields = ("ticket_number",)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("pnr", "user", "status", "total_amount", "currency", "created_at")
    list_filter = ("status",)
    search_fields = ("pnr", "user__email")
    inlines = [SegmentInline, PassengerInline]


admin.site.register(BookingStatusHistory)
