from django.contrib import admin

from .models import Passenger


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ("last_name", "first_name", "owner", "nationality")
    search_fields = ("last_name", "first_name", "owner__email")
