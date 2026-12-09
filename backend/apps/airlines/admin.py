from django.contrib import admin

from .models import Airline, AirlineStaff


@admin.register(Airline)
class AirlineAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "country_code", "is_active")
    search_fields = ("code", "name")
    list_filter = ("is_active",)


@admin.register(AirlineStaff)
class AirlineStaffAdmin(admin.ModelAdmin):
    list_display = ("user", "airline")
    search_fields = ("user__email", "airline__code")
