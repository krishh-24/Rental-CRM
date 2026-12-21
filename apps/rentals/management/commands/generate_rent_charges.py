"""
Management command to generate monthly rent obligations for all active leases.
Can be executed manually or as an automated cron task.
"""
from django.core.management.base import BaseCommand, CommandError

from apps.rentals.services import generate_monthly_rent_charges


class Command(BaseCommand):
    help = 'Generate monthly rent charges for active leases. Defaults to current month.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--month',
            type=str,
            help='Billing month in YYYY-MM format (e.g. 2026-11). Defaults to current month.'
        )

    def handle(self, *args, **options):
        month_str = options.get('month')
        year = None
        month = None

        if month_str:
            try:
                parts = month_str.split('-')
                if len(parts) != 2:
                    raise ValueError
                year = int(parts[0])
                month = int(parts[1])
                if not (1 <= month <= 12):
                    raise ValueError
            except ValueError:
                raise CommandError('Month must be in YYYY-MM format, e.g. 2026-11')

        self.stdout.write(f"Generating rent charges for {month_str or 'current month'}...")
        created_count, skipped_count = generate_monthly_rent_charges(year=year, month=month)

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully generated {created_count} new rent charges. ({skipped_count} active leases skipped as already charged)."
            )
        )
