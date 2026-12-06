import datetime
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date

from operations.reports import export_bookings_csv, export_revenue_csv, export_occupancy_csv


class Command(BaseCommand):
    help = "Generates operational and business intelligence reports in CSV format (bookings, revenue, or occupancy)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--type",
            type=str,
            required=True,
            choices=["bookings", "revenue", "occupancy"],
            help="Type of report to generate (bookings, revenue, or occupancy).",
        )
        parser.add_argument(
            "--output",
            type=str,
            default=None,
            help="Destination file path for the exported CSV report. If omitted, prints report directly to stdout.",
        )
        parser.add_argument(
            "--start-date",
            type=str,
            default=None,
            help="Start date filter for revenue report (YYYY-MM-DD).",
        )
        parser.add_argument(
            "--end-date",
            type=str,
            default=None,
            help="End date filter for revenue report (YYYY-MM-DD).",
        )

    def handle(self, *args, **options):
        report_type = options["type"]
        output_path = options["output"]
        start_str = options.get("start_date")
        end_str = options.get("end_date")

        start_dt = None
        end_dt = None

        if start_str:
            d = parse_date(start_str)
            if not d:
                raise CommandError(f"Invalid --start-date: {start_str}. Must be YYYY-MM-DD.")
            start_dt = timezone.make_aware(datetime.datetime.combine(d, datetime.time.min))

        if end_str:
            d = parse_date(end_str)
            if not d:
                raise CommandError(f"Invalid --end-date: {end_str}. Must be YYYY-MM-DD.")
            end_dt = timezone.make_aware(datetime.datetime.combine(d, datetime.time.max))

        self.stdout.write(self.style.NOTICE(f"Generating {report_type.upper()} report..."))

        if report_type == "bookings":
            csv_content = export_bookings_csv(output_path=output_path)
        elif report_type == "revenue":
            csv_content = export_revenue_csv(start_date=start_dt, end_date=end_dt, output_path=output_path)
        elif report_type == "occupancy":
            csv_content = export_occupancy_csv(output_path=output_path)
        else:
            raise CommandError(f"Unsupported report type: {report_type}")

        if output_path:
            self.stdout.write(
                self.style.SUCCESS(f"Report exported successfully to: {output_path}")
            )
        else:
            self.stdout.write(csv_content)
