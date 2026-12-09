from django.contrib import admin

from .models import CancellationRequest


@admin.register(CancellationRequest)
class CancellationRequestAdmin(admin.ModelAdmin):
    list_display = ("booking", "initiated_by", "status", "total_refund", "created_at")
    list_filter = ("status", "initiated_by")
