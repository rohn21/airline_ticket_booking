import pytest
import datetime
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule
from bookings.models import Booking, Passenger, BookingStatus, PaymentStatus, PassengerType, GenderChoices
from notifications.models import NotificationTemplate, NotificationChannel

User = get_user_model()


@pytest.fixture
def api_client():
    """Provides a clean DRF APIClient instance."""
    return APIClient()


@pytest.fixture
def create_user():
    """Factory fixture to create test users."""
    def _create_user(email="pytest_user@example.com", password="Password123!", is_staff=False):
        return User.objects.create_user(
            email=email,
            password=password,
            is_staff=is_staff,
        )
    return _create_user


@pytest.fixture
def auth_client(api_client, create_user):
    """Fixture returning an authenticated APIClient and the associated user."""
    user = create_user(email="auth_pytest@example.com")
    api_client.force_authenticate(user=user)
    return api_client, user


@pytest.fixture
def flight_stack():
    """Fixture providing a complete flight inventory stack."""
    origin, _ = Airport.objects.get_or_create(
        code="DEL",
        defaults={"name": "Indira Gandhi International", "city": "Delhi", "country": "India"},
    )
    destination, _ = Airport.objects.get_or_create(
        code="BOM",
        defaults={"name": "Chhatrapati Shivaji Maharaj", "city": "Mumbai", "country": "India"},
    )
    airline, _ = Airline.objects.get_or_create(
        code="AI",
        defaults={"name": "Air India", "country": "India"},
    )
    aircraft, _ = Aircraft.objects.get_or_create(
        registration="VT-PYTEST",
        defaults={"model": "A320neo", "seat_capacity": 180},
    )
    route, _ = Route.objects.get_or_create(
        origin=origin,
        destination=destination,
        flight_type="domestic",
        defaults={"distance_km": Decimal("1150.00")},
    )
    dep = timezone.now() + datetime.timedelta(days=2)
    arr = dep + datetime.timedelta(hours=2)

    flight, _ = Flight.objects.get_or_create(
        airline=airline,
        flight_number="AI404",
        departure_time=dep,
        defaults={
            "route": route,
            "aircraft": aircraft,
            "arrival_time": arr,
            "total_seats": 180,
            "seats_available": 180,
            "gate": "A1",
            "terminal": "T3",
        },
    )
    fare_class, _ = FareClass.objects.get_or_create(code="Y", defaults={"name": "Economy"})
    fare_rule, _ = FareRule.objects.get_or_create(
        flight=flight,
        fare_class=fare_class,
        defaults={"price": Decimal("4500.00"), "currency": "INR", "seat_count": 180},
    )

    return {
        "origin": origin,
        "destination": destination,
        "airline": airline,
        "aircraft": aircraft,
        "route": route,
        "flight": flight,
        "fare_class": fare_class,
        "fare_rule": fare_rule,
    }


@pytest.fixture
def seeded_templates():
    """Auto-seeds notification templates for async tasks."""
    t1, _ = NotificationTemplate.objects.get_or_create(
        code="BOOKING_CREATED",
        channel=NotificationChannel.EMAIL,
        defaults={
            "subject": "Booking {pnr} Created",
            "body_text": "Your booking {pnr} for flight {flight_number} is created.",
        },
    )
    t2, _ = NotificationTemplate.objects.get_or_create(
        code="BOOKING_CONFIRMED",
        channel=NotificationChannel.EMAIL,
        defaults={
            "subject": "Booking {pnr} Confirmed",
            "body_text": "Your booking {pnr} is confirmed.",
        },
    )
    return [t1, t2]
