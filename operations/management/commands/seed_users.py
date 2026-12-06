from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.db import transaction

User = get_user_model()


class Command(BaseCommand):
    help = "Seeds standardized user accounts across administrative, operational, agent, and customer personas."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clean",
            action="store_true",
            help="Purge pre-existing test users before seeding.",
        )
        parser.add_argument(
            "--password",
            type=str,
            default="Password123!",
            help="Default password to set for seeded users (default: Password123!).",
        )

    def handle(self, *args, **options):
        clean = options["clean"]
        default_pwd = options["password"]

        USER_SPECS = [
            {
                "email": "admin@airline.com",
                "first_name": "Chief",
                "last_name": "Administrator",
                "is_staff": True,
                "is_superuser": True,
                "role": "Superuser / Admin",
                "phone": "+919876543210",
            },
            {
                "email": "ops@airline.com",
                "first_name": "Flight",
                "last_name": "Operations",
                "is_staff": True,
                "is_superuser": False,
                "role": "Flight Operations Staff",
                "phone": "+919876543211",
            },
            {
                "email": "agent@airline.com",
                "first_name": "Ticketing",
                "last_name": "Desk",
                "is_staff": True,
                "is_superuser": False,
                "role": "Ticketing Agent",
                "phone": "+919876543212",
            },
            {
                "email": "john.doe@example.com",
                "first_name": "John",
                "last_name": "Doe",
                "is_staff": False,
                "is_superuser": False,
                "role": "Frequent Customer",
                "phone": "+919876543213",
            },
            {
                "email": "jane.smith@example.com",
                "first_name": "Jane",
                "last_name": "Smith",
                "is_staff": False,
                "is_superuser": False,
                "role": "Business Traveler",
                "phone": "+919876543214",
            },
            {
                "email": "traveler@example.com",
                "first_name": "Alex",
                "last_name": "Traveler",
                "is_staff": False,
                "is_superuser": False,
                "role": "Standard Customer",
                "phone": "+919876543215",
            },
        ]

        if clean:
            emails = [spec["email"] for spec in USER_SPECS]
            deleted_count, _ = User.all_objects.filter(email__in=emails).delete()
            self.stdout.write(self.style.WARNING(f"Purged {deleted_count} pre-existing seeded user records."))

        created_count = 0
        updated_count = 0

        with transaction.atomic():
            for spec in USER_SPECS:
                user, created = User.objects.get_or_create(
                    email=spec["email"],
                    defaults={
                        "is_staff": spec["is_staff"],
                        "is_superuser": spec["is_superuser"],
                        "is_email_verified": True,
                        "is_active": True,
                    },
                )
                user.set_password(default_pwd)
                user.is_staff = spec["is_staff"]
                user.is_superuser = spec["is_superuser"]
                user.is_email_verified = True
                user.is_active = True
                user.save()

                # Sync user profile
                if hasattr(user, "profile"):
                    user.profile.first_name = spec["first_name"]
                    user.profile.last_name = spec["last_name"]
                    user.profile.phone_number = spec.get("phone", "")
                    user.profile.save()

                if created:
                    created_count += 1
                else:
                    updated_count += 1

                self.stdout.write(f"  • {spec['role']}: {spec['email']}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully seeded users: {created_count} created, {updated_count} updated."
            )
        )
