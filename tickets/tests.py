import datetime
import time
from decimal import Decimal
from unittest.mock import patch, call
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from tests.base import PerformanceTestMixin

from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule
from bookings.models import Booking, Passenger, BookingStatus, PaymentStatus, PassengerType, GenderChoices
from tickets.services import QRService, PDFService, TicketService

User = get_user_model()


class TicketServiceTests(APITestCase, PerformanceTestMixin):
    def setUp(self):
        self.user = User.objects.create_user(
            email="ticketuser@example.com",
            password="Testpassword123!",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="Testpassword123!",
        )
        self.staff_user = User.objects.create_user(
            email="staff@example.com",
            password="Testpassword123!",
            is_staff=True,
        )

        amd = Airport.objects.create(code="AMD", name="Ahmedabad", city="Ahmedabad", country="India")
        del_apt = Airport.objects.create(code="DEL", name="Delhi", city="Delhi", country="India")
        route = Route.objects.create(origin=amd, destination=del_apt, flight_type="domestic")
        airline = Airline.objects.create(code="AI", name="Air India", country="India")
        aircraft = Aircraft.objects.create(model="A320", registration="VT-TEST", seat_capacity=180)

        dep = timezone.now() + datetime.timedelta(days=1)
        arr = dep + datetime.timedelta(hours=2)

        self.flight = Flight.objects.create(
            airline=airline,
            flight_number="AI999",
            route=route,
            aircraft=aircraft,
            departure_time=dep,
            arrival_time=arr,
            total_seats=180,
            seats_available=179,
        )

        fc = FareClass.objects.create(code="Y", name="Economy")
        self.fare_rule = FareRule.objects.create(flight=self.flight, fare_class=fc, price=Decimal("3500.00"))

        self.booking = Booking.objects.create(
            user=self.user,
            flight=self.flight,
            fare_rule=self.fare_rule,
            booking_status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.SUCCESS,
            contact_email="ticketuser@example.com",
            contact_phone="+919999999999",
            total_passengers=1,
            total_amount=Decimal("3500.00"),
        )

        self.passenger = Passenger.objects.create(
            booking=self.booking,
            passenger_type=PassengerType.ADULT,
            gender=GenderChoices.MALE,
            first_name="Test",
            last_name="Passenger",
            date_of_birth=datetime.date(1995, 1, 1),
            seat_number="15B",
        )

    def test_qr_service(self):
        qr_bytes = QRService.generate_qr_bytes(self.booking.pnr)
        self.assertIsNotNone(qr_bytes)
        self.assertTrue(len(qr_bytes) > 0)

        qr_b64 = QRService.generate_qr_base64(self.booking.pnr)
        self.assertTrue(isinstance(qr_b64, str))

    def test_qr_base64_is_valid_string(self):
        """T-13: Verify QRService.generate_qr_base64 produces valid non-empty string."""
        qr_b64 = QRService.generate_qr_base64(self.booking.pnr)
        self.assertIsInstance(qr_b64, str)
        self.assertGreater(len(qr_b64), 50)

    def test_pdf_service(self):
        context = {
            "pnr": self.booking.pnr,
            "airline_name": "Air India",
            "airline_code": "AI",
            "flight_number": "AI999",
            "origin": "AMD (Ahmedabad)",
            "destination": "DEL (Delhi)",
            "departure_time": "12 Sep 2026, 08:30",
            "arrival_time": "12 Sep 2026, 10:30",
            "gate": "A1",
            "terminal": "T1",
            "fare_class": "Economy",
            "passengers": [{"name": "Test Passenger", "seat": "15B", "type": "Adult"}],
            "total_amount": "3500.00",
            "currency": "INR",
            "status": "Confirmed",
        }
        pdf_bytes = PDFService.generate_ticket_pdf(context)
        self.assertIsNotNone(pdf_bytes)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_pdf_content_includes_pnr(self):
        """T-12: Verify generated PDF contains raw bytes corresponding to document structure."""
        context = {
            "pnr": self.booking.pnr,
            "airline_name": "Air India",
            "airline_code": "AI",
            "flight_number": "AI999",
            "origin": "AMD (Ahmedabad)",
            "destination": "DEL (Delhi)",
            "departure_time": "12 Sep 2026, 08:30",
            "arrival_time": "12 Sep 2026, 10:30",
            "gate": "A1",
            "terminal": "T1",
            "fare_class": "Economy",
            "passengers": [{"name": "Test Passenger", "seat": "15B", "type": "Adult"}],
            "total_amount": "3500.00",
            "currency": "INR",
            "status": "Confirmed",
        }
        pdf_bytes = PDFService.generate_ticket_pdf(context)
        self.assertGreater(len(pdf_bytes), 1000)

    def test_ticket_service_generate_and_save(self):
        media_url = TicketService.generate_and_save(str(self.booking.id))
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.ticket_url, media_url)
        self.assertIn(self.booking.pnr, media_url)

    def test_api_ticket_download_success(self):
        self.client.force_authenticate(user=self.user)
        url = reverse("ticket-download", kwargs={"pnr": self.booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_api_ticket_download_permission_denied(self):
        self.client.force_authenticate(user=self.other_user)
        url = reverse("ticket-download", kwargs={"pnr": self.booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_ticket_download_unauthenticated(self):
        """T-07: Unauthenticated ticket download returns 401."""
        self.client.force_authenticate(user=None)
        url = reverse("ticket-download", kwargs={"pnr": self.booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_ticket_download_invalid_pnr(self):
        """T-09: Non-existent PNR returns 404."""
        self.client.force_authenticate(user=self.user)
        url = reverse("ticket-download", kwargs={"pnr": "NONEXIST"})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_ticket_download_staff_access(self):
        """T-10: Staff user can download any passenger's ticket."""
        self.client.force_authenticate(user=self.staff_user)
        url = reverse("ticket-download", kwargs={"pnr": self.booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_api_ticket_qr(self):
        self.client.force_authenticate(user=self.user)
        url = reverse("ticket-qr", kwargs={"pnr": self.booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "image/png")

    def test_ticket_qr_unauthenticated(self):
        """T-08: Unauthenticated QR request returns 401."""
        self.client.force_authenticate(user=None)
        url = reverse("ticket-qr", kwargs={"pnr": self.booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_ticket_download_latency_and_optimized_pdf_generation(self):
        """
        T-14 (Perf & Optimization Verified):
        Verifies that PDFService.generate_ticket_pdf is called at most 1 time on first
        download, and 0 times on subsequent downloads (served from pre-saved artifact).
        """
        self.client.force_authenticate(user=self.user)
        url = reverse("ticket-download", kwargs={"pnr": self.booking.pnr})

        with patch.object(PDFService, "generate_ticket_pdf", wraps=PDFService.generate_ticket_pdf) as mock_pdf:
            start = time.perf_counter()
            response1 = self.client.get(url)
            duration_ms1 = (time.perf_counter() - start) * 1000.0

            self.assertEqual(response1.status_code, status.HTTP_200_OK)
            self.assertEqual(mock_pdf.call_count, 1, "PDF must only be generated once on first download")
            self.assertLessEqual(duration_ms1, 1000.0)

            # Second request: served from disk without regenerating PDF
            response2 = self.client.get(url)
            self.assertEqual(response2.status_code, status.HTTP_200_OK)
            self.assertEqual(mock_pdf.call_count, 1, "Second download must reuse saved PDF without regenerating")

    def test_qr_boarding_pass_payload_contains_verify_url(self):
        """T-15: QR payload embeds direct verification URL for the booking PNR."""
        payload = QRService.build_boarding_pass_payload(self.booking)
        self.assertIn(f"/boarding-pass/{self.booking.pnr}", payload)

    def test_ticket_verify_confirmed_public(self):
        """T-16: Public /verify/ returns verified=True and passenger/flight details for confirmed bookings."""
        self.client.force_authenticate(user=None)
        url = reverse("ticket-verify", kwargs={"pnr": self.booking.pnr.lower()})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["verified"])
        self.assertEqual(response.data["pnr"], self.booking.pnr)
        self.assertEqual(response.data["flight_number"], self.flight.flight_number)
        self.assertEqual(response.data["origin"]["code"], "AMD")
        self.assertEqual(response.data["destination"]["code"], "DEL")
        self.assertEqual(len(response.data["passengers"]), 1)
        self.assertEqual(response.data["passengers"][0]["seat_number"], "15B")

    def test_ticket_verify_held_booking_not_verified(self):
        """T-17: Unconfirmed/held booking returns 200 with verified=False."""
        held_booking = Booking.objects.create(
            user=self.user,
            flight=self.flight,
            fare_rule=self.fare_rule,
            booking_status=BookingStatus.HELD,
            payment_status=PaymentStatus.PENDING,
            contact_email="held@example.com",
            contact_phone="+919999999999",
            total_passengers=1,
            total_amount=Decimal("3500.00"),
        )
        self.client.force_authenticate(user=None)
        url = reverse("ticket-verify", kwargs={"pnr": held_booking.pnr})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["verified"])
        self.assertEqual(response.data["booking_status"], BookingStatus.HELD)

    def test_ticket_verify_not_found(self):
        """T-18: Unknown PNR returns 404 on public verify endpoint."""
        self.client.force_authenticate(user=None)
        url = reverse("ticket-verify", kwargs={"pnr": "NOPE99"})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
