import csv
import datetime
from decimal import Decimal
import os
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from flights.models import Airport, Route


DEFAULT_ROUTES_CATALOG = [
    {"origin": "DEL", "dest": "BOM", "type": "domestic", "dist": "1148.00", "duration_min": 130, "code": "DEL-BOM"},
    {"origin": "BOM", "dest": "DEL", "type": "domestic", "dist": "1148.00", "duration_min": 135, "code": "BOM-DEL"},
    {"origin": "DEL", "dest": "BLR", "type": "domestic", "dist": "1740.00", "duration_min": 165, "code": "DEL-BLR"},
    {"origin": "BLR", "dest": "DEL", "type": "domestic", "dist": "1740.00", "duration_min": 165, "code": "BLR-DEL"},
    {"origin": "BOM", "dest": "BLR", "type": "domestic", "dist": "842.00", "duration_min": 105, "code": "BOM-BLR"},
    {"origin": "BLR", "dest": "BOM", "type": "domestic", "dist": "842.00", "duration_min": 105, "code": "BLR-BOM"},
    {"origin": "DEL", "dest": "HYD", "type": "domestic", "dist": "1253.00", "duration_min": 135, "code": "DEL-HYD"},
    {"origin": "HYD", "dest": "DEL", "type": "domestic", "dist": "1253.00", "duration_min": 135, "code": "HYD-DEL"},
    {"origin": "BOM", "dest": "MAA", "type": "domestic", "dist": "1032.00", "duration_min": 115, "code": "BOM-MAA"},
    {"origin": "MAA", "dest": "BOM", "type": "domestic", "dist": "1032.00", "duration_min": 115, "code": "MAA-BOM"},
    {"origin": "DEL", "dest": "DXB", "type": "international", "dist": "2190.00", "duration_min": 230, "code": "DEL-DXB"},
    {"origin": "DXB", "dest": "DEL", "type": "international", "dist": "2190.00", "duration_min": 215, "code": "DXB-DEL"},
    {"origin": "BOM", "dest": "LHR", "type": "international", "dist": "7190.00", "duration_min": 570, "code": "BOM-LHR"},
    {"origin": "LHR", "dest": "BOM", "type": "international", "dist": "7190.00", "duration_min": 540, "code": "LHR-BOM"},
]


class Command(BaseCommand):
    help = "Imports airport route networks from a CSV file or standard built-in route catalog."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            type=str,
            default=None,
            help="Path to CSV file containing route definitions (columns: origin_code, destination_code, flight_type, distance_km, duration_minutes, code).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate route entries and print parsed results without modifying the database.",
        )

    def handle(self, *args, **options):
        file_path = options["file"]
        dry_run = options["dry_run"]

        records = []
        if file_path:
            if not os.path.exists(file_path):
                raise CommandError(f"Route file not found: {file_path}")
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    records.append({
                        "origin": row["origin_code"].strip().upper(),
                        "dest": row["destination_code"].strip().upper(),
                        "type": row.get("flight_type", "domestic").strip().lower(),
                        "dist": row.get("distance_km", "0").strip(),
                        "duration_min": int(row.get("duration_minutes", 120)),
                        "code": row.get("code", f"{row['origin_code']}-{row['destination_code']}").strip(),
                    })
        else:
            records = DEFAULT_ROUTES_CATALOG

        self.stdout.write(self.style.NOTICE(f"Processing {len(records)} route definitions (dry_run={dry_run})..."))

        created_count = 0
        updated_count = 0

        with transaction.atomic():
            for item in records:
                origin_airport = Airport.objects.filter(code=item["origin"]).first()
                dest_airport = Airport.objects.filter(code=item["dest"]).first()

                if not origin_airport:
                    if dry_run:
                        self.stdout.write(self.style.WARNING(f"Origin airport {item['origin']} missing (would create in commit mode)."))
                    else:
                        origin_airport = Airport.objects.create(
                            code=item["origin"],
                            name=f"{item['origin']} Airport",
                            city=item["origin"],
                            country="India" if item["type"] == "domestic" else "International",
                        )

                if not dest_airport:
                    if dry_run:
                        self.stdout.write(self.style.WARNING(f"Destination airport {item['dest']} missing (would create in commit mode)."))
                    else:
                        dest_airport = Airport.objects.create(
                            code=item["dest"],
                            name=f"{item['dest']} Airport",
                            city=item["dest"],
                            country="India" if item["type"] == "domestic" else "International",
                        )

                if dry_run:
                    self.stdout.write(f"  [VALID] {item['origin']} -> {item['dest']} ({item['type']}, {item['dist']} km)")
                    continue

                duration = datetime.timedelta(minutes=int(item["duration_min"]))
                dist_km = Decimal(str(item["dist"]))

                route, created = Route.objects.update_or_create(
                    origin=origin_airport,
                    destination=dest_airport,
                    flight_type=item["type"],
                    defaults={
                        "code": item.get("code") or f"{item['origin']}-{item['dest']}",
                        "distance_km": dist_km,
                        "estimated_duration": duration,
                    },
                )

                if created:
                    created_count += 1
                else:
                    updated_count += 1

                self.stdout.write(f"  ✓ {route.code}: {origin_airport.code} → {dest_airport.code} ({route.flight_type})")

            if dry_run:
                self.stdout.write(self.style.SUCCESS(f"Dry run validated {len(records)} routes successfully. No changes written."))
                return

        self.stdout.write(
            self.style.SUCCESS(
                f"Route import finished: {created_count} created, {updated_count} updated."
            )
        )
