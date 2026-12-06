from django.urls import path
from .views import (
    PaymentCreateOrderView,
    PaymentVerifyView,
    PaymentWebhookView,
    PaymentDetailView,
)

urlpatterns = [
    path("payments/create-order/", PaymentCreateOrderView.as_view(), name="payment-create-order"),
    path("payments/verify/", PaymentVerifyView.as_view(), name="payment-verify"),
    path("payments/webhook/", PaymentWebhookView.as_view(), name="payment-webhook"),
    path("payments/<uuid:pk>/", PaymentDetailView.as_view(), name="payment-detail"),
]
