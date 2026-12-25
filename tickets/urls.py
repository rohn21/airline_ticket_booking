from django.urls import path
from tickets.views import TicketDownloadView, TicketQRView, TicketVerifyView

urlpatterns = [
    path("tickets/<str:pnr>/download/", TicketDownloadView.as_view(), name="ticket-download"),
    path("tickets/<str:pnr>/qr/", TicketQRView.as_view(), name="ticket-qr"),
    path("tickets/<str:pnr>/verify/", TicketVerifyView.as_view(), name="ticket-verify"),
]
