"""
Services for Rent Management: automated charge generation and financial operations.
"""
import calendar
import datetime
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.rentals.models import Lease, LeaseStatus, PaymentStatus, RentCharge


def generate_monthly_rent_charges(year=None, month=None):
    """
    Generate RentCharge records for all active leases for a given month and year.
    If year or month is omitted, defaults to the current calendar month.
    
    Guarantees:
    - Only generates charges for leases with status ACTIVE.
    - Idempotent: Skips leases that already have a charge for that billing month.
    - Accurately computes due_date considering month lengths (e.g. Feb 28/29).
    - Returns tuple (created_count, skipped_count).
    """
    today = timezone.localdate()
    year = year or today.year
    month = month or today.month

    billing_month = datetime.date(year, month, 1)
    max_days_in_month = calendar.monthrange(year, month)[1]

    # Query active leases
    active_leases = Lease.objects.filter(status=LeaseStatus.ACTIVE).select_related('shop', 'tenant')

    created_count = 0
    skipped_count = 0

    with transaction.atomic():
        for lease in active_leases:
            # Check if charge already exists
            if RentCharge.objects.filter(lease=lease, billing_month=billing_month).exists():
                skipped_count += 1
                continue

            # Calculate due date: cap rent_due_day to month's last day
            due_day = min(lease.rent_due_day, max_days_in_month)
            due_date = datetime.date(year, month, due_day)

            # Determine initial status
            initial_status = PaymentStatus.OVERDUE if today > due_date else PaymentStatus.PENDING

            RentCharge.objects.create(
                lease=lease,
                billing_month=billing_month,
                due_date=due_date,
                amount_due=lease.monthly_rent,
                amount_paid=Decimal('0.00'),
                status=initial_status
            )
            created_count += 1

    return created_count, skipped_count
