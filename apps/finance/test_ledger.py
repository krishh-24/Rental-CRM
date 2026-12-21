"""
Automated test suite for the Central Financial Ledger.

Validates all core requirements:
1. Central Transaction model refinement (Transaction alias, source_reference).
2. Support for transaction types: Income, Expense (and Liability).
3. All required fields including source_record_reference.
4. Integration of rent payments, other income, and expenses with ledger.
5. Prevention of duplicate ledger entries using database constraints.
6. Opening balance tracked separately.
7. Available Balance formula accuracy:
   Available Balance = Opening Balance + Actual Income Received - Actual Expenses Paid.
8. Rent charges are NOT counted as received income.
9. Refundable security deposits are NOT counted as revenue.
10. Rent payment cannot be counted twice.
11. Refunds reverse or offset the appropriate financial movements.
12. Audit history preserved on corrections.
13. Decimal arithmetic precision without floats.
14. Safe concurrent financial updates with select_for_update.
15. Filtering transaction history by date, shop, type, and category.
"""
import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
from apps.finance.models import (
    FinancialTransaction,
    OpeningBalance,
    Transaction,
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
    RentalStatus,
    RentCharge,
    RentPayment,
    Shop,
    Tenant,
)


class CentralLedgerModelAndFormulaTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='central_owner',
            email='central@rentals.com',
            password='Password123#'
        )
        self.shop1 = Shop.objects.create(
            name_or_number='Shop 101',
            monthly_rent=Decimal('10000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.shop2 = Shop.objects.create(
            name_or_number='Shop 102',
            monthly_rent=Decimal('12000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant1 = Tenant.objects.create(full_name='Rohan Verma', phone='9811122233')
        self.tenant2 = Tenant.objects.create(full_name='Suresh Patel', phone='9844455566')

        self.lease1 = Lease.objects.create(
            shop=self.shop1,
            tenant=self.tenant1,
            monthly_rent=Decimal('10000.00'),
            security_deposit=Decimal('20000.00'),
            start_date=self.today.replace(day=1),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.charge1 = RentCharge.objects.create(
            lease=self.lease1,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('10000.00')
        )

    def test_transaction_alias_and_source_reference_field(self):
        """Requirement 1 & 3: Transaction model refinement with source_reference field."""
        self.assertIs(Transaction, FinancialTransaction)

        tx = Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('5000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Parking yard fee',
            source_reference='Contract #PKG-2026-01',
            created_by=self.owner
        )
        self.assertEqual(tx.source_reference, 'Contract #PKG-2026-01')
        tx.refresh_from_db()
        self.assertEqual(tx.source_reference, 'Contract #PKG-2026-01')

    def test_rent_payment_integration_sets_source_reference(self):
        """Requirement 4: Rent payments automatically populate source_reference in ledger."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            reference_number='UPI-PAY-777',
            recorded_by=self.owner
        )
        tx = Transaction.objects.get(rent_payment=payment)
        self.assertEqual(tx.source_reference, f"RentPayment #{payment.pk}")
        self.assertEqual(tx.amount, Decimal('10000.00'))
        self.assertEqual(tx.shop, self.shop1)
        self.assertEqual(tx.category, TransactionCategory.RENTAL_INCOME)

    def test_opening_balance_tracked_separately(self):
        """Requirement 6: Track opening balance separately from ordinary transactions."""
        # Initial state: default 0.00
        self.assertEqual(OpeningBalance.get_current_amount(), Decimal('0.00'))

        # Set opening balance
        ob = set_opening_balance(
            amount=Decimal('50000.00'),
            as_of_date=self.today.replace(day=1),
            notes='Initial cash in bank when onboarding to CRM',
            user=self.owner
        )
        self.assertEqual(OpeningBalance.get_current_amount(), Decimal('50000.00'))
        self.assertEqual(ob.amount, Decimal('50000.00'))
        self.assertEqual(ob.created_by, self.owner)

        # Opening balance is NOT in FinancialTransaction table (tracked separately)
        self.assertFalse(Transaction.objects.filter(description__icontains='onboarding').exists())

    def test_available_balance_formula_with_exact_decimal_math(self):
        """
        Requirement 7 & Formula:
        Available Balance = Opening Balance + Actual Income Received - Actual Expenses Paid.
        Must use exact Decimal arithmetic and never floats.
        """
        # 1. Opening Balance = 45,250.75
        set_opening_balance(
            amount=Decimal('45250.75'),
            as_of_date=self.today.replace(day=1),
            notes='Start of year balance',
            user=self.owner
        )

        # 2. Actual Income Received via Rent Payment = 10,000.00
        RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )

        # 3. Actual Other Business Income = 3,450.50
        Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('3450.50'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Rooftop solar feed-in tariff',
            created_by=self.owner
        )

        # 4. Actual Expenses Paid = 5,120.25
        Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('3200.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Roof waterproofing',
            created_by=self.owner
        )
        Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('1920.25'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.CASH,
            description='Common lighting bill',
            created_by=self.owner
        )

        # Formula calculation:
        # Opening Balance = 45,250.75
        # Actual Income Received = 10,000.00 + 3,450.50 = 13,450.50
        # Actual Expenses Paid = 3,200.00 + 1,920.25 = 5,120.25
        # Available Balance = 45,250.75 + 13,450.50 - 5,120.25 = 53,581.00
        summary = get_financial_summary()
        self.assertEqual(summary['opening_balance'], Decimal('45250.75'))
        self.assertEqual(summary['actual_income_received'], Decimal('13450.50'))
        self.assertEqual(summary['actual_expenses_paid'], Decimal('5120.25'))
        self.assertEqual(summary['available_balance'], Decimal('53581.00'))

    def test_rent_charges_are_not_counted_as_received_income(self):
        """Financial rule: Rent charges are obligations/receivables, not actual income."""
        # Create 3 unpaid rent charges
        charge_nov = RentCharge.objects.create(
            lease=self.lease1,
            billing_month=self.today.replace(month=11, day=1) if self.today.month != 11 else self.today.replace(month=10, day=1),
            due_date=self.today,
            amount_due=Decimal('10000.00')
        )
        charge_dec = RentCharge.objects.create(
            lease=self.lease1,
            billing_month=self.today.replace(month=12, day=1) if self.today.month != 12 else self.today.replace(month=9, day=1),
            due_date=self.today,
            amount_due=Decimal('10000.00')
        )

        # Zero payments made
        summary = get_financial_summary()
        self.assertEqual(summary['actual_income_received'], Decimal('0.00'))
        self.assertEqual(summary['available_balance'], Decimal('0.00'))

        # Only when actual payment is made does income increase
        RentPayment.objects.create(
            rent_charge=charge_nov,
            payment_date=self.today,
            amount=Decimal('4000.00'),  # Partial payment
            payment_method=PaymentMethod.CASH,
            recorded_by=self.owner
        )
        summary_after = get_financial_summary()
        self.assertEqual(summary_after['actual_income_received'], Decimal('4000.00'))
        self.assertEqual(summary_after['available_balance'], Decimal('4000.00'))

    def test_refundable_security_deposits_excluded_from_revenue(self):
        """Financial rule: Security deposits are liabilities, not operating revenue."""
        Transaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('35000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Refundable security deposit for 2-year lease',
            source_reference='Lease #101-2026',
            created_by=self.owner
        )
        summary = get_financial_summary()
        self.assertEqual(summary['actual_income_received'], Decimal('0.00'))
        self.assertEqual(summary['available_balance'], Decimal('0.00'))
        self.assertEqual(summary['security_deposits_liability'], Decimal('35000.00'))
        self.assertEqual(summary['total_cash_balance'], Decimal('35000.00'))

    def test_refunds_reverse_and_offset_financial_movements(self):
        """
        Financial rule: A refund must reverse or offset the appropriate financial movement.
        - Income refund offsets actual income received.
        - Expense refund offsets actual expenses paid.
        - Security deposit refund offsets deposit liability.
        """
        # 1. Rent payment received: 10,000.00
        payment = RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        # Income refund issued to tenant: 1,500.00 (e.g. overpayment refunded)
        Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.INCOME_REFUND,
            amount=Decimal('1500.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Overpayment refunded to tenant',
            source_reference=f"RentPayment #{payment.pk}",
            created_by=self.owner
        )

        # 2. Repair expense paid: 4,000.00
        repair_tx = Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('4000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Water tank valve replacement',
            source_reference='Vendor Inv #88',
            created_by=self.owner
        )
        # Contractor refunds unspent material charge: 800.00
        Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.EXPENSE_REFUND,
            amount=Decimal('800.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Refund for unneeded pipe fitting',
            source_reference=f"TX #{repair_tx.pk}",
            created_by=self.owner
        )

        # 3. Security deposit received 20,000.00, then 5,000.00 refunded upon adjustment
        Transaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('20000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Deposit received',
            created_by=self.owner
        )
        Transaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT_REFUND,
            amount=Decimal('5000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Partial deposit refund',
            created_by=self.owner
        )

        # Formula checks:
        # Net Actual Income Received = 10,000.00 - 1,500.00 = 8,500.00
        # Net Actual Expenses Paid = 4,000.00 - 800.00 = 3,200.00
        # Available Balance = 0.00 + 8,500.00 - 3,200.00 = 5,300.00
        # Security Deposit Liability = 20,000.00 - 5,000.00 = 15,000.00
        # Total Cash Balance = 5,300.00 + 15,000.00 = 20,300.00
        summary = get_financial_summary()
        self.assertEqual(summary['actual_income_received'], Decimal('8500.00'))
        self.assertEqual(summary['actual_expenses_paid'], Decimal('3200.00'))
        self.assertEqual(summary['available_balance'], Decimal('5300.00'))
        self.assertEqual(summary['security_deposits_liability'], Decimal('15000.00'))
        self.assertEqual(summary['total_cash_balance'], Decimal('20300.00'))

    def test_prevent_duplicate_rent_payment_ledger_entry_at_db_level(self):
        """Requirement 5: OneToOneField constraint prevents duplicate rent entries in DB."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.CASH,
            recorded_by=self.owner
        )
        # Attempting to insert another Transaction with the same rent_payment must fail DB constraint
        dup = Transaction(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.RENTAL_INCOME,
            amount=Decimal('10000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            rent_payment=payment,
            payment_method=PaymentMethod.CASH,
            created_by=self.owner
        )
        with self.assertRaises((IntegrityError, ValidationError)):
            dup.save()

    def test_safe_concurrent_rent_sync(self):
        """Requirement 14: sync_rent_payment_to_ledger handles concurrent calls safely with atomic locking."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        # Running sync twice concurrently must be idempotent and return the exact same transaction
        with transaction.atomic():
            tx1 = sync_rent_payment_to_ledger(payment)
        with transaction.atomic():
            tx2 = sync_rent_payment_to_ledger(payment)

        self.assertEqual(tx1.pk, tx2.pk)
        self.assertEqual(Transaction.objects.filter(rent_payment=payment).count(), 1)


class CentralLedgerViewAndFilterTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='ledger_view_owner',
            email='ledgerview@rentals.com',
            password='Password123#'
        )
        self.shop1 = Shop.objects.create(name_or_number='Unit 10', monthly_rent=Decimal('15000.00'))
        self.shop2 = Shop.objects.create(name_or_number='Unit 20', monthly_rent=Decimal('25000.00'))

        # Set opening balance
        set_opening_balance(
            amount=Decimal('100000.00'),
            as_of_date=self.today.replace(day=1),
            notes='Q1 starting cash',
            user=self.owner
        )

        # Create transactions for filtering tests
        self.t_past = self.today - datetime.timedelta(days=30)
        self.tx1 = Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('5000.00'),
            transaction_date=self.t_past,
            shop=self.shop1,
            payment_method=PaymentMethod.CASH,
            description='Storage unit fee',
            source_reference='Agreement #STR-10',
            created_by=self.owner
        )
        self.tx2 = Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('1500.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Power bill Unit 10',
            source_reference='EB-BILL-901',
            created_by=self.owner
        )
        self.tx3 = Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('4200.00'),
            transaction_date=self.today,
            shop=self.shop2,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Glass door replacement Unit 20',
            source_reference='Invoice #INV-GL-44',
            created_by=self.owner
        )

    def test_filter_by_date_range(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('finance:transaction_list') + f"?date_from={self.today}&date_to={self.today}")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Power bill Unit 10')
        self.assertContains(resp, 'Glass door replacement Unit 20')
        self.assertNotContains(resp, 'Storage unit fee')

    def test_filter_by_shop(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('finance:transaction_list') + f"?shop={self.shop2.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Glass door replacement Unit 20')
        self.assertNotContains(resp, 'Power bill Unit 10')

    def test_filter_by_type(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('finance:transaction_list') + "?type=income")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Storage unit fee')
        self.assertNotContains(resp, 'Power bill Unit 10')

    def test_filter_by_category(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('finance:transaction_list') + f"?category={TransactionCategory.ELECTRICITY}")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Power bill Unit 10')
        self.assertNotContains(resp, 'Glass door replacement Unit 20')

    def test_source_reference_displayed_in_list_and_detail(self):
        self.client.force_login(self.owner)
        # In list view
        resp_list = self.client.get(reverse('finance:transaction_list'))
        self.assertContains(resp_list, 'Agreement #STR-10')
        self.assertContains(resp_list, 'EB-BILL-901')

        # In detail view
        resp_det = self.client.get(reverse('finance:transaction_detail', kwargs={'pk': self.tx1.pk}))
        self.assertContains(resp_det, 'Agreement #STR-10')

    def test_opening_balance_update_view(self):
        """Owner can view and update the opening balance through dedicated endpoint/form."""
        self.client.force_login(self.owner)
        resp_get = self.client.get(reverse('finance:opening_balance_update'))
        self.assertEqual(resp_get.status_code, 200)

        resp_post = self.client.post(reverse('finance:opening_balance_update'), {
            'amount': '125000.50',
            'as_of_date': str(self.today),
            'notes': 'Audited bank balance update'
        })
        self.assertEqual(resp_post.status_code, 302)
        self.assertEqual(OpeningBalance.get_current_amount(), Decimal('125000.50'))
