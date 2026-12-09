from django.urls import path

from . import views

urlpatterns = [
    path("me/transactions/", views.MyTransactionsView.as_view(), name="my-transactions"),
    path("me/refunds/", views.MyRefundsView.as_view(), name="my-refunds"),
    path("payments/<uuid:pk>/receipt/", views.ReceiptView.as_view(), name="payment-receipt"),
]
