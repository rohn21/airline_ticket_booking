import csv
import io
from decimal import Decimal
from django.db.models import Count, Sum, Q
from django.utils import timezone
from bookings.models import Booking, BookingStatus, PaymentStatus
from flights.models import Flight


def export_bookings_csv(queryset=None, output_path=None):
    """
    Exports booking records to CSV format.
    If output_path is provided, writes to the file; otherwise returns CSV string.
    """
    if queryset is None:
        queryset = (
            Booking.objects.filter(is_deleted=False)
            .select_related("flight", "flight__route__origin", "flight__route__destination", "flight__airline")
            .order_by("-created_at")
        )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "PNR",
        "Flight Number",
        "Airline",
        "Origin",
        "Destination",
        "Departure Time",
        "Arrival Time",
        "Contact Email",
        "Total Passengers",
        "Total Amount",
        "Currency",
        "Booking Status",
        "Payment Status",
        "Created At",
    ])

    for b in queryset:
        origin_code = b.flight.route.origin.code if b.flight and b.flight.route else "N/A"
        dest_code = b.flight.route.destination.code if b.flight and b.flight.route else "N/A"
        airline_code = b.flight.airline.code if b.flight and b.flight.airline else "N/A"
        dep_time = b.flight.departure_time.isoformat() if b.flight and b.flight.departure_time else "N/A"
        arr_time = b.flight.arrival_time.isoformat() if b.flight and b.flight.arrival_time else "N/A"

        writer.writerow([
            b.pnr,
            b.flight.flight_number if b.flight else "N/A",
            airline_code,
            origin_code,
            dest_code,
            dep_time,
            arr_time,
            b.contact_email,
            b.total_passengers,
            f"{b.total_amount:.2f}",
            b.currency,
            b.booking_status,
            b.payment_status,
            b.created_at.isoformat() if b.created_at else "N/A",
        ])

    csv_data = output.getvalue()
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(csv_data)

    return csv_data


def export_revenue_csv(start_date=None, end_date=None, output_path=None):
    """
    Aggregates financial performance and booking counts grouped by Flight.
    """
    qs = Flight.objects.filter(is_deleted=False).select_related("airline", "route__origin", "route__destination")

    booking_filter = Q(bookings__is_deleted=False)
    if start_date:
        booking_filter &= Q(bookings__created_at__gte=start_date)
    if end_date:
        booking_filter &= Q(bookings__created_at__lte=end_date)

    flights = qs.annotate(
        total_bookings=Count("bookings", filter=booking_filter, distinct=True),
        confirmed_bookings=Count(
            "bookings",
            filter=booking_filter & Q(bookings__booking_status__in=[BookingStatus.CONFIRMED, BookingStatus.TICKETED]),
            distinct=True,
        ),
        cancelled_bookings=Count(
            "bookings",
            filter=booking_filter & Q(bookings__booking_status=BookingStatus.CANCELLED),
            distinct=True,
        ),
        revenue=Sum(
            "bookings__total_amount",
            filter=booking_filter & Q(bookings__payment_status=PaymentStatus.SUCCESS),
        ),
    ).order_by("-revenue")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Flight Number",
        "Airline",
        "Origin",
        "Destination",
        "Departure Time",
        "Total Bookings",
        "Confirmed Bookings",
        "Cancelled Bookings",
        "Total Revenue",
        "Average Booking Value",
    ])

    for fl in flights:
        rev = fl.revenue or Decimal("0.00")
        conf = fl.confirmed_bookings or 0
        avg_val = (rev / conf) if conf > 0 else Decimal("0.00")
        origin_code = fl.route.origin.code if fl.route else "N/A"
        dest_code = fl.route.destination.code if fl.route else "N/A"
        airline_code = fl.airline.code if fl.airline else "N/A"

        writer.writerow([
            fl.flight_number,
            airline_code,
            origin_code,
            dest_code,
            fl.departure_time.isoformat() if fl.departure_time else "N/A",
            fl.total_bookings or 0,
            conf,
            fl.cancelled_bookings or 0,
            f"{rev:.2f}",
            f"{avg_val:.2f}",
        ])

    csv_data = output.getvalue()
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(csv_data)

    return csv_data


def export_occupancy_csv(output_path=None):
    """
    Exports flight seat load factor and inventory utilization metrics to CSV.
    """
    flights = (
        Flight.objects.filter(is_deleted=False)
        .select_related("airline", "route__origin", "route__destination")
        .order_by("departure_time")
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Flight Number",
        "Airline",
        "Origin",
        "Destination",
        "Departure Time",
        "Total Seats",
        "Available Seats",
        "Booked Seats",
        "Load Factor (%)",
    ])

    for fl in flights:
        tot = fl.total_seats or 0
        avail = fl.seats_available or 0
        booked = max(0, tot - avail)
        load_factor = (booked / tot * 100.0) if tot > 0 else 0.0
        origin_code = fl.route.origin.code if fl.route else "N/A"
        dest_code = fl.route.destination.code if fl.route else "N/A"

        writer.writerow([
            fl.flight_number,
            fl.airline.code if fl.airline else "N/A",
            origin_code,
            dest_code,
            fl.departure_time.isoformat() if fl.departure_time else "N/A",
            tot,
            avail,
            booked,
            f"{load_factor:.1f}%",
        ])

    csv_data = output.getvalue()
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(csv_data)

    return csv_data
