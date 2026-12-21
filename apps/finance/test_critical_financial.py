"""
Dedicated Critical Financial Test Suite.

Directly validates all 7 critical financial invariants required by specifications:
1. Rent is NOT counted before receiving payment (obligations != cash).
2. Partial payments are calculated with exact Decimal accuracy.
3. Expenses strictly reduce the available balance.
4. Security deposits are tracked as liabilities, never treated as operating revenue.
5. No payment is counted twice (database constraints + idempotent sync).
6. Correcting/voiding a transaction preserves complete audit history without data loss.
7. Concurrent transactions do not create incorrect balances or race conditions.
"""
import concurrent.futures
import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from apps.core.models import User
from apps.finance.models import (
    FinancialTransaction,
    OpeningBalance,
    TransactionCategory,
    TransactionType,
)
from apps.finance.services import (
    get_financial_summary,
    set_opening_balance,
    sync_rent_payment_to_ledger,
)
from apps.rentals.models import (
    Lease,
    LeaseStatus,
    PaymentMethod,
    PaymentStatus,
    RentalStatus,
    RentCharge,
    RentPayment,
    Shop,
    Tenant,
)


class CriticalFinancialInvariantsTestCase(TestCase):
    """
    Unit and integration tests for financial invariants 1 through 6.
    """

    def setUp(self):
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='crit_fin_owner',
            email='crit_fin@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop-CRIT-01',
            monthly_rent=Decimal('20000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant = Tenant.objects.create(
            full_name='Aarav Mehta',
            phone='9812345678'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('20000.00'),
            security_deposit=Decimal('40000.00'),
            start_date=self.today.replace(day=1),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )

    def test_1_rent_not_counted_before_receiving_payment(self):
        """
        Verify that rent due is not counted as income.
        Only money actually received via RentPayment should increase the financial balance.
        """
        # Create an unpaid RentCharge for ₹20,000.00
        charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('20000.00')
        )
        self.assertEqual(charge.status, PaymentStatus.PENDING)
        self.assertEqual(charge.amount_paid, Decimal('0.00'))
        self.assertEqual(charge.pending_amount, Decimal('20000.00'))

        # Fetch financial summary
        summary = get_financial_summary()

        # Invariant checks
        self.assertEqual(summary['actual_income_received'], Decimal('0.00'))
        self.assertEqual(summary['available_balance'], Decimal('0.00'))
        self.assertEqual(summary['rental_income'], Decimal('0.00'))
        self.assertEqual(summary['total_revenue'], Decimal('0.00'))
        self.assertEqual(FinancialTransaction.objects.count(), 0)

    def test_2_partial_payments_calculation_and_status(self):
        """
        Verify that partial payments are calculated correctly:
        - amount_paid accumulates accurately
        - pending_amount decreases accurately
        - status transitions correctly (PENDING -> PARTIALLY_PAID -> PAID)
        - ledger receives exact payment amounts
        """
        charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('15000.00')
        )

        # Payment 1: ₹5,000.00
        p1 = RentPayment.objects.create(
            rent_charge=charge,
            payment_date=self.today,
            amount=Decimal('5000.00'),
            payment_method=PaymentMethod.CASH,
            recorded_by=self.owner
        )
        charge.refresh_from_db()
        self.assertEqual(charge.amount_paid, Decimal('5000.00'))
        self.assertEqual(charge.pending_amount, Decimal('10000.00'))
        self.assertEqual(charge.status, PaymentStatus.PARTIALLY_PAID)
        self.assertEqual(get_financial_summary()['available_balance'], Decimal('5000.00'))

        # Payment 2: ₹6,000.00
        p2 = RentPayment.objects.create(
            rent_charge=charge,
            payment_date=self.today,
            amount=Decimal('6000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        charge.refresh_from_db()
        self.assertEqual(charge.amount_paid, Decimal('11000.00'))
        self.assertEqual(charge.pending_amount, Decimal('4000.00'))
        self.assertEqual(charge.status, PaymentStatus.PARTIALLY_PAID)
        self.assertEqual(get_financial_summary()['available_balance'], Decimal('11000.00'))

        # Payment 3: ₹4,000.00 (settles full amount)
        p3 = RentPayment.objects.create(
            rent_charge=charge,
            payment_date=self.today,
            amount=Decimal('4000.00'),
            payment_method=PaymentMethod.BANK_TRANSFER,
            recorded_by=self.owner
        )
        charge.refresh_from_db()
        self.assertEqual(charge.amount_paid, Decimal('15000.00'))
        self.assertEqual(charge.pending_amount, Decimal('0.00'))
        self.assertEqual(charge.status, PaymentStatus.PAID)
        self.assertEqual(get_financial_summary()['available_balance'], Decimal('15000.00'))

    def test_3_expenses_reduce_available_balance(self):
        """
        Verify that expenses strictly reduce the available balance:
        Available Balance = Opening Balance + Income - Expenses
        """
        set_opening_balance(Decimal('100000.00'), as_of_date=self.today, user=self.owner)

        # Record income of ₹25,000.00
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('25000.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.BANK_TRANSFER,
            created_by=self.owner
        )

        summary_pre = get_financial_summary()
        self.assertEqual(summary_pre['available_balance'], Decimal('125000.00'))

        # Expense 1: Repairs ₹12,345.50
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('12345.50'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.UPI,
            created_by=self.owner
        )

        # Expense 2: Electricity ₹3,210.25
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('3210.25'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.UPI,
            created_by=self.owner
        )

        summary_post = get_financial_summary()
        expected_expenses = Decimal('12345.50') + Decimal('3210.25')  # ₹15,555.75
        expected_balance = Decimal('125000.00') - expected_expenses   # ₹109,444.25

        self.assertEqual(summary_post['actual_expenses_paid'], expected_expenses)
        self.assertEqual(summary_post['available_balance'], expected_balance)

    def test_4_security_deposits_not_treated_as_revenue(self):
        """
        Verify that security deposits are treated strictly as liabilities and do NOT
        inflate operational income or available revenue balance.
        """
        set_opening_balance(Decimal('50000.00'), as_of_date=self.today, user=self.owner)

        # Receive security deposit of ₹40,000.00
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('40000.00'),
            transaction_date=self.today,
            shop=self.shop,
            lease=self.lease,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Refundable security deposit for lease',
            created_by=self.owner
        )

        summary = get_financial_summary()
        # Invariants:
        self.assertEqual(summary['actual_income_received'], Decimal('0.00'), "Deposit must not count as revenue")
        self.assertEqual(summary['available_balance'], Decimal('50000.00'), "Available balance must not include deposit")
        self.assertEqual(summary['security_deposits_liability'], Decimal('40000.00'))
        self.assertEqual(summary['total_cash_balance'], Decimal('90000.00'), "Total cash includes liability")

        # Partial refund of security deposit: ₹15,000.00
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT_REFUND,
            amount=Decimal('15000.00'),
            transaction_date=self.today,
            shop=self.shop,
            lease=self.lease,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Refund portion of deposit',
            created_by=self.owner
        )

        summary2 = get_financial_summary()
        self.assertEqual(summary2['actual_income_received'], Decimal('0.00'))
        self.assertEqual(summary2['available_balance'], Decimal('50000.00'))
        self.assertEqual(summary2['security_deposits_liability'], Decimal('25000.00'))
        self.assertEqual(summary2['total_cash_balance'], Decimal('75000.00'))

    def test_5_no_payment_counted_twice(self):
        """
        Verify that no payment is counted twice.
        Guaranteed by:
        1. OneToOneField(RentPayment) on FinancialTransaction
        2. Idempotent sync_rent_payment_to_ledger
        """
        charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('10000.00')
        )
        payment = RentPayment.objects.create(
            rent_charge=charge,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )

        # RentPayment.save() already triggered sync; verify exactly 1 ledger transaction exists
        self.assertEqual(FinancialTransaction.objects.filter(rent_payment=payment).count(), 1)

        # Attempt to insert a second transaction manually pointing to the same payment
        with transaction.atomic():
            with self.assertRaises((ValidationError, IntegrityError)):
                FinancialTransaction.objects.create(
                    transaction_type=TransactionType.INCOME,
                    category=TransactionCategory.RENTAL_INCOME,
                    amount=Decimal('10000.00'),
                    transaction_date=self.today,
                    rent_payment=payment,
                    payment_method=PaymentMethod.UPI,
                    created_by=self.owner
                )

        # Calling sync_rent_payment_to_ledger again must be idempotent
        tx2 = sync_rent_payment_to_ledger(payment)
        self.assertEqual(FinancialTransaction.objects.filter(rent_payment=payment).count(), 1)
        self.assertEqual(get_financial_summary()['actual_income_received'], Decimal('10000.00'))

    def test_6_correcting_transaction_preserves_audit_history(self):
        """
        Verify that correcting/voiding a transaction preserves audit history:
        - Record is not hard-deleted from database
        - Void reason, timestamp, and user are stored
        - Financial calculations automatically exclude voided transactions
        """
        charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('12000.00')
        )
        payment = RentPayment.objects.create(
            rent_charge=charge,
            payment_date=self.today,
            amount=Decimal('12000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        charge.refresh_from_db()
        self.assertEqual(charge.amount_paid, Decimal('12000.00'))
        self.assertEqual(get_financial_summary()['actual_income_received'], Decimal('12000.00'))

        # Owner voids the payment due to returned check / UPI bounce
        void_reason = "UPI transaction reversed by bank"
        payment.void(reason=void_reason, user=self.owner)

        # Verify RentPayment audit state
        payment.refresh_from_db()
        self.assertTrue(payment.is_void)
        self.assertEqual(payment.void_reason, void_reason)
        self.assertIsNotNone(payment.voided_at)
        self.assertEqual(payment.voided_by, self.owner)

        # Verify charge balances roll back accurately
        charge.refresh_from_db()
        self.assertEqual(charge.amount_paid, Decimal('0.00'))
        self.assertEqual(charge.pending_amount, Decimal('12000.00'))
        self.assertEqual(charge.status, PaymentStatus.PENDING)

        # Verify General Ledger transaction audit state
        tx = FinancialTransaction.objects.get(rent_payment=payment)
        self.assertTrue(tx.is_void)
        self.assertEqual(tx.void_reason, void_reason)
        self.assertIsNotNone(tx.voided_at)
        self.assertEqual(tx.voided_by, self.owner)

        # Verify Financial Balance excludes the voided transaction
        summary = get_financial_summary()
        self.assertEqual(summary['actual_income_received'], Decimal('0.00'))
        self.assertEqual(summary['available_balance'], Decimal('0.00'))


class ConcurrentFinancialTransactionsTestCase(TransactionTestCase):
    """
    Test 7: Multi-threaded concurrency testing for financial balance integrity.
    Uses TransactionTestCase to allow real database commits across multiple threads.
    """

    def setUp(self):
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='concurrent_owner',
            email='concurrent@rentals.com',
            password='Password123#'
        )
        set_opening_balance(Decimal('100000.00'), as_of_date=self.today, user=self.owner)

        # Create 5 distinct shops, tenants, leases, and charges
        self.charges = []
        for i in range(1, 6):
            shop = Shop.objects.create(
                name_or_number=f'Shop-CONC-{i}',
                monthly_rent=Decimal('10000.00'),
                rental_status=RentalStatus.OCCUPIED
            )
            tenant = Tenant.objects.create(
                full_name=f'Tenant {i}',
                phone=f'980000000{i}'
            )
            lease = Lease.objects.create(
                shop=shop,
                tenant=tenant,
                monthly_rent=Decimal('10000.00'),
                security_deposit=Decimal('20000.00'),
                start_date=self.today.replace(day=1),
                rent_due_day=5,
                status=LeaseStatus.ACTIVE
            )
            charge = RentCharge.objects.create(
                lease=lease,
                billing_month=self.today.replace(day=1),
                due_date=self.today + datetime.timedelta(days=5),
                amount_due=Decimal('10000.00')
            )
            self.charges.append(charge)

    def test_7_concurrent_transactions_balance_integrity(self):
        """
        Verify that concurrent rent payments and expenses executed simultaneously
        across multiple worker threads do not produce race conditions, corrupted
        records, or incorrect available balances.
        """
        num_payments = 5
        payment_amount = Decimal('10000.00')   # 5 * 10,000 = 50,000 total income
        num_expenses = 5
        expense_amount = Decimal('2500.00')    # 5 * 2,500 = 12,500 total expenses

        def record_payment_worker(charge_id):
            connections.close_all()
            try:
                with transaction.atomic():
                    charge = RentCharge.objects.select_for_update().get(pk=charge_id)
                    p = RentPayment.objects.create(
                        rent_charge=charge,
                        payment_date=self.today,
                        amount=payment_amount,
                        payment_method=PaymentMethod.UPI,
                        recorded_by=self.owner
                    )
                    return ('PAYMENT', p.pk)
            finally:
                connections.close_all()

        def record_expense_worker(idx):
            connections.close_all()
            try:
                with transaction.atomic():
                    tx = FinancialTransaction.objects.create(
                        transaction_type=TransactionType.EXPENSE,
                        category=TransactionCategory.MAINTENANCE,
                        amount=expense_amount,
                        transaction_date=self.today,
                        payment_method=PaymentMethod.BANK_TRANSFER,
                        description=f'Concurrent maintenance expense #{idx}',
                        created_by=self.owner
                    )
                    return ('EXPENSE', tx.pk)
            finally:
                connections.close_all()

        # Execute 5 payments and 5 expenses concurrently
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for charge in self.charges:
                futures.append(executor.submit(record_payment_worker, charge.pk))
            for i in range(num_expenses):
                futures.append(executor.submit(record_expense_worker, i))

            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        self.assertEqual(len(results), 10)

        # Verify all 5 charges are marked PAID
        for charge in self.charges:
            charge.refresh_from_db()
            self.assertEqual(charge.amount_paid, payment_amount)
            self.assertEqual(charge.pending_amount, Decimal('0.00'))
            self.assertEqual(charge.status, PaymentStatus.PAID)

        # Invariant balance verification:
        # Opening Balance: ₹100,000.00
        # Income Received: ₹50,000.00
        # Expenses Paid: ₹12,500.00
        # Available Balance: 100,000 + 50,000 - 12,500 = ₹137,500.00
        summary = get_financial_summary()
        expected_income = payment_amount * num_payments
        expected_expenses = expense_amount * num_expenses
        expected_balance = Decimal('100000.00') + expected_income - expected_expenses

        self.assertEqual(summary['actual_income_received'], expected_income)
        self.assertEqual(summary['actual_expenses_paid'], expected_expenses)
        self.assertEqual(summary['available_balance'], expected_balance)
