from django.contrib import admin

from apps.travel_documents.models import TravelDocument


@admin.register(TravelDocument)
class TravelDocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "passenger",
        "document_type",
        "issuing_country",
        "expiry_date",
        "verification_status",
        "created_at",
    )
    list_filter = (
        "document_type",
        "issuing_country",
        "verification_status",
    )
    search_fields = (
        "passenger__first_name",
        "passenger__last_name",
    )
    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )
    ordering = ("expiry_date",)
