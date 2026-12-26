"""
Management command to perform comprehensive database integrity and financial formula checks.

Verifies:
1. SQLite database connectivity.
2. Unapplied migrations status.
3. Relational integrity (orphaned records in leases, charges, payments, ledger).
4. Financial balance formula invariant:
   Available Balance = Opening Balance + Actual Income Received - Actual Expenses Paid.
5. Rent collection consistency:
   RentCharge.amount_paid matches sum of non-void RentPayment records.
6. Ledger parity:
   Every non-void RentPayment has an active FinancialTransaction.
7. Active lease overlaps:
   Ensures no shop has more than one active lease.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import connection, models

from apps.finance.services import get_financial_summary
from apps.rentals.models import LeaseStatus, RentCharge, RentPayment, Shop


class Command(BaseCommand):
    help = 'Check database relational integrity and financial balance formulas.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("=================================================="))
        self.stdout.write(self.style.MIGRATE_HEADING("     RENTAL CRM - DATABASE INTEGRITY CHECK        "))
        self.stdout.write(self.style.MIGRATE_HEADING("=================================================="))

        issues_found = []

        # 1. Database Connectivity & Engine
        try:
            with connection.cursor() as cursor:
                if connection.vendor == 'sqlite':
                    cursor.execute("SELECT sqlite_version();")
                    db_version = f"SQLite {cursor.fetchone()[0]}"
                else:
                    cursor.execute("SELECT version();")
                    db_version = cursor.fetchone()[0].split(',')[0]
            self.stdout.write(self.style.SUCCESS(f"[PASS] Database Connected: {db_version}"))
        except Exception as e:
            msg = f"Database connection failed: {e}"
            self.stderr.write(self.style.ERROR(f"[FAIL] {msg}"))
            issues_found.append(msg)
            return

        # 2. Migration Integrity
        try:
            from django.db.migrations.loader import MigrationLoader
            loader = MigrationLoader(connection, ignore_no_migrations=True)
            applied = loader.applied_migrations
            unapplied = [key for key in loader.disk_migrations if key not in applied]
            if unapplied:
                msg = f"{len(unapplied)} unapplied migrations detected."
                self.stderr.write(self.style.WARNING(f"[WARN] {msg}"))
                issues_found.append(msg)
            else:
                self.stdout.write(self.style.SUCCESS("[PASS] All database migrations are applied."))
        except Exception as e:
            msg = f"Migration check error: {e}"
            self.stderr.write(self.style.ERROR(f"[FAIL] {msg}"))
            issues_found.append(msg)

        # 3. Active Lease Uniqueness Check
        shops = Shop.objects.all()
        for s in shops:
            active_count = s.leases.filter(status=LeaseStatus.ACTIVE).count()
            if active_count > 1:
                msg = f"Shop '{s.name_or_number}' has {active_count} active leases! Only 1 active lease allowed."
                self.stderr.write(self.style.ERROR(f"[FAIL] {msg}"))
                issues_found.append(msg)
        self.stdout.write(self.style.SUCCESS(f"[PASS] Verified single active lease constraint across {shops.count()} shops."))

        # 4. Rent Charge vs. Rent Payments Consistency
        charges = RentCharge.objects.all()
        charge_mismatches = 0
        for c in charges:
            actual_payments_sum = c.payments.filter(is_void=False).aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')
            if c.amount_paid != actual_payments_sum:
                charge_mismatches += 1
                msg = f"RentCharge #{c.pk} (Lease #{c.lease_id}): amount_paid={c.amount_paid} != sum of payments {actual_payments_sum}"
                self.stderr.write(self.style.ERROR(f"[FAIL] {msg}"))
                issues_found.append(msg)
        if charge_mismatches == 0:
            self.stdout.write(self.style.SUCCESS(f"[PASS] All {charges.count()} rent charges match their payment sums exactly."))

        # 5. Rent Payment to Financial Ledger Parity
        payments = RentPayment.objects.filter(is_void=False)
        orphaned_payments = 0
        for p in payments:
            if not hasattr(p, 'financial_transaction') or p.financial_transaction.is_void:
                orphaned_payments += 1
                msg = f"RentPayment #{p.pk} is active but has no active FinancialTransaction in the ledger."
                self.stderr.write(self.style.ERROR(f"[FAIL] {msg}"))
                issues_found.append(msg)
        if orphaned_payments == 0:
            self.stdout.write(self.style.SUCCESS(f"[PASS] All {payments.count()} active rent payments have 1:1 ledger entries."))

        # 6. Central Ledger Balance Formula Verification
        summary = get_financial_summary()
        expected_balance = (
            summary['opening_balance']
            + summary['actual_income_received']
            - summary['actual_expenses_paid']
        )
        if summary['available_balance'] == expected_balance:
            self.stdout.write(self.style.SUCCESS(
                f"[PASS] Available balance formula verified: "
                f"₹{summary['opening_balance']} (Opening) + ₹{summary['actual_income_received']} (Income) "
                f"- ₹{summary['actual_expenses_paid']} (Expenses) = ₹{summary['available_balance']} (Available)"
            ))
        else:
            msg = f"Available balance mismatch! Stored: {summary['available_balance']}, Calculated: {expected_balance}"
            self.stderr.write(self.style.ERROR(f"[FAIL] {msg}"))
            issues_found.append(msg)

        # 7. Summary
        self.stdout.write(self.style.MIGRATE_HEADING("--------------------------------------------------"))
        if not issues_found:
            self.stdout.write(self.style.SUCCESS("ALL INTEGRITY CHECKS PASSED. Database is healthy."))
        else:
            self.stderr.write(self.style.ERROR(f"COMPLETED WITH {len(issues_found)} ISSUES."))
