import time
import datetime
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.test.utils import CaptureQueriesContext
from django.db import connection
from rest_framework.test import APITestCase

from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule
from bookings.models import (
    Booking,
    Passenger,
    BookingStatus,
    PaymentStatus,
    PassengerType,
    GenderChoices,
)

User = get_user_model()


class PerformanceTestMixin:
    """
    Mixin for measuring execution latency, response time, and DB query counts.
    Provides baselines for current API behavior to evaluate future optimizations.
    """

    def measure_latency(self, func, *args, **kwargs):
        """
        Executes a callable and measures wall-clock time in milliseconds.
        Returns (result, duration_ms).
        """
        start = time.perf_counter()
        result = func(*args, **kwargs)
        duration_ms = (time.perf_counter() - start) * 1000.0
        return result, duration_ms

    def assert_latency_under(self, max_ms, func, *args, **kwargs):
        """
        Asserts that the callable executes within `max_ms` milliseconds.
        Returns the result of the callable.
        """
        result, duration_ms = self.measure_latency(func, *args, **kwargs)
        self.assertLessEqual(
            duration_ms,
            max_ms,
            f"Latency exceeded limit: took {duration_ms:.2f}ms, expected <= {max_ms}ms",
        )
        return result

    def assert_queries_and_latency(self, max_queries, max_ms, func, *args, **kwargs):
        """
        Asserts both database query count and latency within defined limits.
        """
        with CaptureQueriesContext(connection) as ctx:
            start = time.perf_counter()
            result = func(*args, **kwargs)
            duration_ms = (time.perf_counter() - start) * 1000.0

        query_count = len(ctx.captured_queries)
        self.assertLessEqual(
            query_count,
            max_queries,
            f"Query count exceeded: executed {query_count} queries, expected <= {max_queries}",
        )
        self.assertLessEqual(
            duration_ms,
            max_ms,
            f"Latency exceeded: took {duration_ms:.2f}ms, expected <= {max_ms}ms",
        )
        return result, duration_ms, query_count


class BaseTestCase(APITestCase, PerformanceTestMixin):
    """
    Base test case with common factories and performance utilities.
    """

    def create_user(self, email="user@example.com", password="Password123!", is_staff=False):
        user = User.objects.create_user(
            email=email,
            password=password,
            is_staff=is_staff,
        )
        return user

    def create_flight_stack(
        self,
        origin_code="AMD",
        destination_code="DEL",
        airline_code="AI",
        flight_number="AI101",
        price=Decimal("4500.00"),
        seats=180,
    ):
        origin, _ = Airport.objects.get_or_create(
            code=origin_code,
            defaults={"name": f"{origin_code} Airport", "city": origin_code, "country": "India"},
        )
        destination, _ = Airport.objects.get_or_create(
            code=destination_code,
            defaults={"name": f"{destination_code} Airport", "city": destination_code, "country": "India"},
        )
        airline, _ = Airline.objects.get_or_create(
            code=airline_code,
            defaults={"name": f"{airline_code} Airline", "country": "India"},
        )
        aircraft, _ = Aircraft.objects.get_or_create(
            registration=f"VT-{airline_code}{origin_code}{destination_code}",
            defaults={"model": "Airbus A320neo", "seat_capacity": seats},
        )
        route, _ = Route.objects.get_or_create(
            origin=origin,
            destination=destination,
            flight_type="domestic",
            defaults={"distance_km": Decimal("950.00")},
        )
        dep = timezone.now() + datetime.timedelta(days=2)
        arr = dep + datetime.timedelta(hours=2)

        flight, _ = Flight.objects.get_or_create(
            airline=airline,
            flight_number=flight_number,
            departure_time=dep,
            defaults={
                "route": route,
                "aircraft": aircraft,
                "arrival_time": arr,
                "total_seats": seats,
                "seats_available": seats,
                "gate": "A1",
                "terminal": "T2",
            },
        )
        fare_class, _ = FareClass.objects.get_or_create(code="Y", defaults={"name": "Economy"})
        fare_rule, _ = FareRule.objects.get_or_create(
            flight=flight,
            fare_class=fare_class,
            defaults={
                "price": price,
                "currency": "INR",
                "seat_count": seats,
            },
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

    def create_booking(
        self,
        user=None,
        flight_stack=None,
        passenger_count=1,
        status=BookingStatus.CONFIRMED,
        payment_status=PaymentStatus.SUCCESS,
    ):
        if user is None:
            user = self.create_user(email=f"booker_{time.time()}@example.com")
        if flight_stack is None:
            flight_stack = self.create_flight_stack()

        flight = flight_stack["flight"]
        fare_rule = flight_stack["fare_rule"]
        total_amount = fare_rule.price * Decimal(passenger_count)

        booking = Booking.objects.create(
            user=user,
            flight=flight,
            fare_rule=fare_rule,
            booking_status=status,
            payment_status=payment_status,
            contact_email=user.email,
            contact_phone="+919876543210",
            total_passengers=passenger_count,
            total_amount=total_amount,
            currency="INR",
        )

        passengers = []
        for i in range(passenger_count):
            p = Passenger.objects.create(
                booking=booking,
                passenger_type=PassengerType.ADULT,
                gender=GenderChoices.MALE,
                first_name=f"Passenger{i+1}",
                last_name="Test",
                date_of_birth=datetime.date(1990, 1, 1),
                seat_number=f"{i+1}A",
            )
            passengers.append(p)

        return booking, passengers
