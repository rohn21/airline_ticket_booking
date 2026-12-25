import datetime
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule


class Command(BaseCommand):
    help = "Seeds comprehensive flight inventory (Airports, Airlines, Aircraft, Routes, Flights, and FareRules)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=14,
            help="Number of future days to generate flight departures for (default: 14).",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Purge existing scheduled flights before generating new inventory.",
        )

    def handle(self, *args, **options):
        days_ahead = options["days"]
        clear = options["clear"]

        self.stdout.write(self.style.NOTICE(f"Generating flight inventory for next {days_ahead} days..."))

        with transaction.atomic():
            if clear:
                del_count, _ = Flight.objects.filter(status="scheduled").delete()
                self.stdout.write(self.style.WARNING(f"Cleared {del_count} existing scheduled flights."))

            # 1. Airports
            AIRPORT_DATA = [
                {"code": "DEL", "name": "Indira Gandhi International Airport", "city": "New Delhi", "country": "India", "latitude": Decimal("28.556200"), "longitude": Decimal("77.100000")},
                {"code": "BOM", "name": "Chhatrapati Shivaji Maharaj International Airport", "city": "Mumbai", "country": "India", "latitude": Decimal("19.089600"), "longitude": Decimal("72.865600")},
                {"code": "BLR", "name": "Kempegowda International Airport", "city": "Bengaluru", "country": "India", "latitude": Decimal("13.198600"), "longitude": Decimal("77.706600")},
                {"code": "HYD", "name": "Rajiv Gandhi International Airport", "city": "Hyderabad", "country": "India", "latitude": Decimal("17.240300"), "longitude": Decimal("78.429400")},
                {"code": "MAA", "name": "Chennai International Airport", "city": "Chennai", "country": "India", "latitude": Decimal("12.994100"), "longitude": Decimal("80.170900")},
                {"code": "DXB", "name": "Dubai International Airport", "city": "Dubai", "country": "United Arab Emirates", "latitude": Decimal("25.253200"), "longitude": Decimal("55.365700")},
                {"code": "LHR", "name": "London Heathrow Airport", "city": "London", "country": "United Kingdom", "latitude": Decimal("51.470000"), "longitude": Decimal("-0.454300")},
            ]
            airports = {}
            for ap in AIRPORT_DATA:
                obj, _ = Airport.objects.update_or_create(code=ap["code"], defaults=ap)
                airports[ap["code"]] = obj

            # 2. Airlines
            AIRLINE_DATA = [
                {"code": "AI", "name": "Air India", "country": "India"},
                {"code": "6E", "name": "IndiGo", "country": "India"},
                {"code": "UK", "name": "Vistara", "country": "India"},
                {"code": "EK", "name": "Emirates", "country": "United Arab Emirates"},
                {"code": "BA", "name": "British Airways", "country": "United Kingdom"},
            ]
            airlines = {}
            for al in AIRLINE_DATA:
                obj, _ = Airline.objects.get_or_create(code=al["code"], defaults=al)
                airlines[al["code"]] = obj

            # 3. Aircrafts
            AIRCRAFT_DATA = [
                {"model": "Airbus A320neo", "registration": "VT-EXA", "seat_capacity": 180},
                {"model": "Boeing 737 MAX 8", "registration": "VT-EXB", "seat_capacity": 189},
                {"model": "Boeing 787-9 Dreamliner", "registration": "VT-EXC", "seat_capacity": 256},
                {"model": "Boeing 777-300ER", "registration": "A6-EXD", "seat_capacity": 354},
            ]
            aircrafts = {}
            for ac in AIRCRAFT_DATA:
                obj, _ = Aircraft.objects.get_or_create(registration=ac["registration"], defaults=ac)
                aircrafts[ac["registration"]] = obj

            # 4. Fare Classes
            fc_econ, _ = FareClass.objects.get_or_create(code="Y", defaults={"name": "Economy"})
            fc_biz, _ = FareClass.objects.get_or_create(code="J", defaults={"name": "Business"})
            fc_first, _ = FareClass.objects.get_or_create(code="F", defaults={"name": "First"})

            # 5. Routes
            ROUTE_DATA = [
                {"origin": "DEL", "dest": "BOM", "type": "domestic", "dist": Decimal("1148.00"), "duration": datetime.timedelta(hours=2, minutes=10)},
                {"origin": "BOM", "dest": "DEL", "type": "domestic", "dist": Decimal("1148.00"), "duration": datetime.timedelta(hours=2, minutes=15)},
                {"origin": "DEL", "dest": "BLR", "type": "domestic", "dist": Decimal("1740.00"), "duration": datetime.timedelta(hours=2, minutes=45)},
                {"origin": "BLR", "dest": "DEL", "type": "domestic", "dist": Decimal("1740.00"), "duration": datetime.timedelta(hours=2, minutes=45)},
                {"origin": "BOM", "dest": "BLR", "type": "domestic", "dist": Decimal("842.00"), "duration": datetime.timedelta(hours=1, minutes=45)},
                {"origin": "DEL", "dest": "DXB", "type": "international", "dist": Decimal("2190.00"), "duration": datetime.timedelta(hours=3, minutes=50)},
                {"origin": "BOM", "dest": "LHR", "type": "international", "dist": Decimal("7190.00"), "duration": datetime.timedelta(hours=9, minutes=30)},
            ]
            routes = []
            for r in ROUTE_DATA:
                route_obj, _ = Route.objects.get_or_create(
                    origin=airports[r["origin"]],
                    destination=airports[r["dest"]],
                    flight_type=r["type"],
                    defaults={
                        "code": f"{r['origin']}-{r['dest']}",
                        "distance_km": r["dist"],
                        "estimated_duration": r["duration"],
                    },
                )
                routes.append((route_obj, r["duration"]))

            # 6. Flights Schedules
            FLIGHT_TEMPLATES = [
                {"fn": "AI101", "airline": "AI", "route_idx": 0, "dep_hr": 7, "dep_min": 0, "ac": "VT-EXA", "base_price": Decimal("4800.00"), "terminal": "T3", "gate": "12A"},
                {"fn": "AI102", "airline": "AI", "route_idx": 1, "dep_hr": 11, "dep_min": 30, "ac": "VT-EXA", "base_price": Decimal("4950.00"), "terminal": "T2", "gate": "44B"},
                {"fn": "6E204", "airline": "6E", "route_idx": 0, "dep_hr": 14, "dep_min": 15, "ac": "VT-EXB", "base_price": Decimal("4200.00"), "terminal": "T1", "gate": "22C"},
                {"fn": "UK815", "airline": "UK", "route_idx": 2, "dep_hr": 9, "dep_min": 45, "ac": "VT-EXC", "base_price": Decimal("5900.00"), "terminal": "T3", "gate": "16A"},
                {"fn": "UK816", "airline": "UK", "route_idx": 3, "dep_hr": 16, "dep_min": 0, "ac": "VT-EXC", "base_price": Decimal("5800.00"), "terminal": "T1", "gate": "08"},
                {"fn": "6E409", "airline": "6E", "route_idx": 4, "dep_hr": 18, "dep_min": 20, "ac": "VT-EXB", "base_price": Decimal("3600.00"), "terminal": "T2", "gate": "31"},
                {"fn": "EK511", "airline": "EK", "route_idx": 5, "dep_hr": 20, "dep_min": 45, "ac": "A6-EXD", "base_price": Decimal("18500.00"), "terminal": "T3", "gate": "02B"},
                {"fn": "BA138", "airline": "BA", "route_idx": 6, "dep_hr": 2, "dep_min": 30, "ac": "VT-EXC", "base_price": Decimal("48000.00"), "terminal": "T2", "gate": "10"},
            ]

            now = timezone.now()
            today = now.date()
            flights_created = 0

            for d in range(days_ahead):
                flight_date = today + datetime.timedelta(days=d)

                for tpl in FLIGHT_TEMPLATES:
                    route, duration = routes[tpl["route_idx"]]
                    airline = airlines[tpl["airline"]]
                    aircraft = aircrafts[tpl["ac"]]

                    dep_dt = timezone.make_aware(
                        datetime.datetime.combine(
                            flight_date,
                            datetime.time(tpl["dep_hr"], tpl["dep_min"])
                        )
                    )
                    arr_dt = dep_dt + duration

                    # Only create future or present flights
                    if dep_dt < now - datetime.timedelta(hours=2):
                        continue

                    flight, created = Flight.objects.get_or_create(
                        airline=airline,
                        flight_number=tpl["fn"],
                        departure_time=dep_dt,
                        defaults={
                            "route": route,
                            "aircraft": aircraft,
                            "arrival_time": arr_dt,
                            "status": "scheduled",
                            "total_seats": aircraft.seat_capacity,
                            "seats_available": aircraft.seat_capacity,
                            "terminal": tpl["terminal"],
                            "gate": tpl["gate"],
                        },
                    )

                    if created:
                        flights_created += 1

                        # Economy Fare Rule
                        FareRule.objects.get_or_create(
                            flight=flight,
                            fare_class=fc_econ,
                            defaults={
                                "price": tpl["base_price"],
                                "currency": "INR",
                                "refundable": False,
                                "baggage_allowance_kg": 15,
                                "seat_count": int(aircraft.seat_capacity * 0.8),
                            },
                        )

                        # Business Fare Rule
                        FareRule.objects.get_or_create(
                            flight=flight,
                            fare_class=fc_biz,
                            defaults={
                                "price": tpl["base_price"] * Decimal("2.8"),
                                "currency": "INR",
                                "refundable": True,
                                "baggage_allowance_kg": 35,
                                "seat_count": int(aircraft.seat_capacity * 0.2),
                            },
                        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Flight inventory seeding complete: {flights_created} new scheduled flights created across {days_ahead} days."
            )
        )
