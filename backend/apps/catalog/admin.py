from django.contrib import admin

from .models import Airport, BaggagePolicy, Fare, Flight


class FareInline(admin.TabularInline):
    model = Fare
    extra = 0


@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ("iata_code", "city", "country_code", "timezone")
    search_fields = ("iata_code", "city", "name")


@admin.register(Flight)
class FlightAdmin(admin.ModelAdmin):
    list_display = ("flight_number", "airline", "origin", "destination", "departure_at", "status", "data_source")
    list_filter = ("status", "airline", "data_source")
    search_fields = ("flight_number",)
    date_hierarchy = "departure_at"
    inlines = [FareInline]


@admin.register(Fare)
class FareAdmin(admin.ModelAdmin):
    list_display = ("flight", "cabin_class", "base_fare", "taxes", "seats_available", "seats_total")
    list_filter = ("cabin_class",)


admin.site.register(BaggagePolicy)
