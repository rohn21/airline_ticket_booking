from django.urls import path

from notifications.consumers import FlightConsumer, NotificationConsumer

websocket_urlpatterns = [
    path("ws/notifications/", NotificationConsumer.as_asgi(), name="ws-notifications"),
    path("ws/flights/", FlightConsumer.as_asgi(), name="ws-flights-live"),
    path("ws/flights/<uuid:flight_id>/", FlightConsumer.as_asgi(), name="ws-flight-detail"),
]
