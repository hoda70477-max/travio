from django.contrib import admin

from .models import Payment, PaymentTransaction, Refund


class _ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(_ReadOnly):
    list_display = ("id", "booking", "amount", "currency", "status", "created_at")
    list_filter = ("status",)


@admin.register(Refund)
class RefundAdmin(_ReadOnly):
    list_display = ("id", "payment", "amount", "status", "created_at")


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(_ReadOnly):
    list_display = ("created_at", "kind", "amount", "succeeded", "provider_reference")
