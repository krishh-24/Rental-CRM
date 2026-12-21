"""
Unit and integration tests for General Income and Expense Management.
Tests all financial invariants:
1. Rent payments are integrated and never recorded twice.
2. Security deposits are tracked separately as liabilities, not revenue.
3. Expenses reduce available balance using exact Decimal arithmetic.
4. Atomic transactions keep multi-record operations consistent.
5. Duplicate submissions are prevented via idempotency keys.
6. Posted financial transactions cannot be permanently deleted (soft-void audit trail only).
"""
import datetime
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
from apps.finance.models import (
    FinancialTransaction,
    TransactionCategory,
    TransactionType,
)
from apps.finance.services import get_financial_summary, sync_rent_payment_to_ledger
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


class FinancialTransactionModelTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='ledger_owner',
            email='ledger@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop A-1',
            monthly_rent=Decimal('15000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant = Tenant.objects.create(
            full_name='Meera Nair',
            phone='9876501234'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('15000.00'),
            security_deposit=Decimal('30000.00'),
            start_date=self.today.replace(day=1),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('15000.00')
        )

    def test_rent_payment_auto_syncs_once_to_ledger(self):
        """Rule 1: Recording a RentPayment creates exactly one FinancialTransaction."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('15000.00'),
            payment_method=PaymentMethod.UPI,
            reference_number='UPI-RENT-001',
            recorded_by=self.owner
        )

        qs = FinancialTransaction.objects.filter(rent_payment=payment)
        self.assertEqual(qs.count(), 1)
        tx = qs.first()
        self.assertEqual(tx.transaction_type, TransactionType.INCOME)
        self.assertEqual(tx.category, TransactionCategory.RENTAL_INCOME)
        self.assertEqual(tx.amount, Decimal('15000.00'))
        self.assertEqual(tx.shop, self.shop)
        self.assertEqual(tx.created_by, self.owner)
        self.assertFalse(tx.is_void)

        # Calling sync again or re-saving payment must NOT create a duplicate
        sync_rent_payment_to_ledger(payment)
        payment.notes = 'Updated remark'
        payment.save()
        self.assertEqual(FinancialTransaction.objects.filter(rent_payment=payment).count(), 1)

    def test_manual_rental_income_without_rent_payment_rejected(self):
        """Rule 1: Prevent manual RENTAL_INCOME transactions unlinked from RentPayment."""
        tx = FinancialTransaction(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.RENTAL_INCOME,
            amount=Decimal('15000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.CASH,
            description='Manual duplicate rent attempt',
            created_by=self.owner
        )
        with self.assertRaises(ValidationError):
            tx.full_clean()

    def test_duplicate_rent_payment_ledger_entry_blocked(self):
        """Rule 1: A single RentPayment cannot be linked to two FinancialTransactions."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.CASH,
            recorded_by=self.owner
        )
        duplicate = FinancialTransaction(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.RENTAL_INCOME,
            amount=Decimal('10000.00'),
            transaction_date=self.today,
            shop=self.shop,
            rent_payment=payment,
            payment_method=PaymentMethod.CASH,
            created_by=self.owner
        )
        with self.assertRaises((ValidationError, IntegrityError)):
            duplicate.save()

    def test_security_deposit_tracked_as_liability_not_revenue(self):
        """Rules 2 & 3: Security deposits are liabilities, excluded from ordinary revenue."""
        # Trying to record security deposit as INCOME must fail validation
        invalid_tx = FinancialTransaction(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('30000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Deposit wrongly typed as income',
            created_by=self.owner
        )
        with self.assertRaises(ValidationError):
            invalid_tx.full_clean()

        # Correctly recorded as LIABILITY
        deposit_tx = FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('30000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Refundable deposit for Shop A-1',
            created_by=self.owner
        )
        self.assertEqual(deposit_tx.transaction_type, TransactionType.LIABILITY)

        summary = get_financial_summary()
        self.assertEqual(summary['total_revenue'], Decimal('0.00'))
        self.assertEqual(summary['available_balance'], Decimal('0.00'))
        self.assertEqual(summary['security_deposits_liability'], Decimal('30000.00'))
        self.assertEqual(summary['total_cash_balance'], Decimal('30000.00'))

    def test_security_deposit_refund_reduces_liability_not_expense(self):
        """Rules 2 & 3: Refunding a security deposit reduces deposit liability, not operating profit."""
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('30000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Initial deposit',
            created_by=self.owner
        )
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT_REFUND,
            amount=Decimal('10000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Partial deposit refund',
            created_by=self.owner
        )

        summary = get_financial_summary()
        self.assertEqual(summary['total_revenue'], Decimal('0.00'))
        self.assertEqual(summary['total_expenses'], Decimal('0.00'))
        self.assertEqual(summary['security_deposits_liability'], Decimal('20000.00'))
        self.assertEqual(summary['total_cash_balance'], Decimal('20000.00'))

    def test_income_and_expenses_exact_decimal_balance(self):
        """Rules 4 & 5: Expenses reduce available balance with exact Decimal arithmetic."""
        # 1. Rental income via RentPayment: 15,000.00
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('15000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        # 2. Other business income: 2,500.55
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('2500.55'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.CASH,
            description='Signage board fee',
            created_by=self.owner
        )
        # 3. Miscellaneous income: 499.45
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.MISC_INCOME,
            amount=Decimal('499.45'),
            transaction_date=self.today,
            payment_method=PaymentMethod.CASH,
            description='Scrap sale',
            created_by=self.owner
        )
        # 4. Security deposit (Liability - must NOT enter revenue): 30,000.00
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('30000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Security deposit',
            created_by=self.owner
        )
        # 5. Expenses across all 6 categories
        expenses = [
            (TransactionCategory.SHOP_REPAIRS, Decimal('1200.10')),
            (TransactionCategory.ELECTRICITY, Decimal('850.25')),
            (TransactionCategory.PLUMBING, Decimal('450.00')),
            (TransactionCategory.MAINTENANCE, Decimal('1000.00')),
            (TransactionCategory.PROPERTY_TAXES, Decimal('2000.50')),
            (TransactionCategory.MISC_EXPENSE, Decimal('199.15')),
        ]
        for cat, amt in expenses:
            FinancialTransaction.objects.create(
                transaction_type=TransactionType.EXPENSE,
                category=cat,
                amount=amt,
                transaction_date=self.today,
                shop=self.shop if cat != TransactionCategory.PROPERTY_TAXES else None,
                payment_method=PaymentMethod.UPI,
                description=f'Expense for {cat}',
                created_by=self.owner
            )

        # Total Revenue = 15000.00 + 2500.55 + 499.45 = 18000.00
        # Total Expenses = 1200.10 + 850.25 + 450.00 + 1000.00 + 2000.50 + 199.15 = 5700.00
        # Available Balance = 18000.00 - 5700.00 = 12300.00
        # Security Deposits Liability = 30000.00
        # Total Cash Balance = 12300.00 + 30000.00 = 42300.00
        summary = get_financial_summary()
        self.assertEqual(summary['rental_income'], Decimal('15000.00'))
        self.assertEqual(summary['other_income'], Decimal('3000.00'))
        self.assertEqual(summary['total_revenue'], Decimal('18000.00'))
        self.assertEqual(summary['total_expenses'], Decimal('5700.00'))
        self.assertEqual(summary['available_balance'], Decimal('12300.00'))
        self.assertEqual(summary['security_deposits_liability'], Decimal('30000.00'))
        self.assertEqual(summary['total_cash_balance'], Decimal('42300.00'))

    def test_cannot_permanently_delete_posted_transaction(self):
        """Rule 8: Posted financial transactions must never be permanently deleted."""
        tx = FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('900.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.UPI,
            description='Monthly electricity bill',
            created_by=self.owner
        )
        with self.assertRaises(ValidationError):
            tx.delete()

        # Bulk queryset delete must also be blocked
        with self.assertRaises(ValidationError):
            FinancialTransaction.objects.filter(pk=tx.pk).delete()

        self.assertTrue(FinancialTransaction.objects.filter(pk=tx.pk).exists())

    def test_void_transaction_preserves_audit_trail_and_updates_balance(self):
        """Rule 8: Soft-voiding excludes transaction from balance while preserving record."""
        tx = FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.PLUMBING,
            amount=Decimal('750.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.CASH,
            description='Pipe leak fix',
            created_by=self.owner
        )
        self.assertEqual(get_financial_summary()['total_expenses'], Decimal('750.00'))

        # Void without reason must fail
        with self.assertRaises(ValidationError):
            tx.void(reason='   ', user=self.owner)

        # Void with reason succeeds
        tx.void(reason='Entered duplicate bill', user=self.owner)
        tx.refresh_from_db()
        self.assertTrue(tx.is_void)
        self.assertEqual(tx.void_reason, 'Entered duplicate bill')
        self.assertEqual(tx.voided_by, self.owner)
        self.assertIsNotNone(tx.voided_at)
        self.assertEqual(get_financial_summary()['total_expenses'], Decimal('0.00'))

    def test_voiding_rent_payment_atomically_voids_ledger_entry(self):
        """Rules 1 & 6: Voiding RentPayment atomically voids linked FinancialTransaction."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('15000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        tx = FinancialTransaction.objects.get(rent_payment=payment)
        self.assertFalse(tx.is_void)
        self.assertEqual(get_financial_summary()['rental_income'], Decimal('15000.00'))

        payment.void(reason='Bank transfer reversed', user=self.owner)
        tx.refresh_from_db()
        self.assertTrue(tx.is_void)
        self.assertEqual(tx.void_reason, 'Bank transfer reversed')
        self.assertEqual(get_financial_summary()['rental_income'], Decimal('0.00'))

    def test_voiding_rent_ledger_entry_atomically_voids_rent_payment_and_charge(self):
        """Rules 1 & 6: Voiding rent-linked FinancialTransaction atomically voids RentPayment & updates RentCharge."""
        payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('15000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.status, PaymentStatus.PAID)

        tx = FinancialTransaction.objects.get(rent_payment=payment)
        tx.void(reason='Voided from general ledger', user=self.owner)

        payment.refresh_from_db()
        self.charge.refresh_from_db()
        self.assertTrue(payment.is_void)
        self.assertEqual(payment.void_reason, 'Voided from general ledger')
        self.assertEqual(self.charge.amount_paid, Decimal('0.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PENDING)

    def test_idempotency_key_prevents_duplicate_model_save(self):
        """Rule 7: Duplicate idempotency keys cannot create duplicate transactions."""
        key = str(uuid.uuid4())
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.MAINTENANCE,
            amount=Decimal('500.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.CASH,
            description='Cleaning',
            idempotency_key=key,
            created_by=self.owner
        )
        dup = FinancialTransaction(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.MAINTENANCE,
            amount=Decimal('500.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.CASH,
            description='Cleaning',
            idempotency_key=key,
            created_by=self.owner
        )
        with self.assertRaises((ValidationError, IntegrityError)):
            dup.save()


class FinanceViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='fin_view_owner',
            email='finview@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop B-2',
            monthly_rent=Decimal('12000.00')
        )

    def test_requires_login(self):
        resp = self.client.get(reverse('finance:transaction_list'))
        self.assertEqual(resp.status_code, 302)

    def test_record_income_and_security_deposit_views(self):
        self.client.force_login(self.owner)

        # GET income form provides an idempotency_key
        get_resp = self.client.get(reverse('finance:income_create'))
        self.assertEqual(get_resp.status_code, 200)
        key1 = get_resp.context['form'].initial['idempotency_key']
        self.assertTrue(key1)

        # POST Security Deposit -> saved as LIABILITY, not INCOME
        post_resp = self.client.post(reverse('finance:income_create'), {
            'category': TransactionCategory.SECURITY_DEPOSIT,
            'amount': '25000.00',
            'transaction_date': str(self.today),
            'shop': self.shop.pk,
            'payment_method': PaymentMethod.BANK_TRANSFER,
            'reference_number': 'NEFT1001',
            'description': 'Tenant security deposit',
            'idempotency_key': key1,
        })
        self.assertEqual(post_resp.status_code, 302)
        tx = FinancialTransaction.objects.get(idempotency_key=key1)
        self.assertEqual(tx.transaction_type, TransactionType.LIABILITY)
        self.assertEqual(tx.amount, Decimal('25000.00'))

        # Duplicate POST with SAME idempotency_key must NOT create a second record
        dup_resp = self.client.post(reverse('finance:income_create'), {
            'category': TransactionCategory.SECURITY_DEPOSIT,
            'amount': '25000.00',
            'transaction_date': str(self.today),
            'shop': self.shop.pk,
            'payment_method': PaymentMethod.BANK_TRANSFER,
            'reference_number': 'NEFT1001',
            'description': 'Tenant security deposit',
            'idempotency_key': key1,
        })
        self.assertEqual(FinancialTransaction.objects.filter(idempotency_key=key1).count(), 1)
        self.assertIn(dup_resp.status_code, (200, 302))

        # Manual RENTAL_INCOME submission via income_create form must be rejected
        bad_resp = self.client.post(reverse('finance:income_create'), {
            'category': TransactionCategory.RENTAL_INCOME,
            'amount': '12000.00',
            'transaction_date': str(self.today),
            'shop': self.shop.pk,
            'payment_method': PaymentMethod.CASH,
            'description': 'Trying to bypass rent management',
            'idempotency_key': str(uuid.uuid4()),
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.assertFalse(FinancialTransaction.objects.filter(category=TransactionCategory.RENTAL_INCOME).exists())

    def test_record_expense_with_receipt_and_duplicate_prevention(self):
        self.client.force_login(self.owner)

        key = str(uuid.uuid4())
        receipt_file = SimpleUploadedFile(
            'bill.pdf',
            b'%PDF-1.4 fake receipt content',
            content_type='application/pdf'
        )
        resp = self.client.post(reverse('finance:expense_create'), {
            'category': TransactionCategory.SHOP_REPAIRS,
            'amount': '3450.75',
            'transaction_date': str(self.today),
            'shop': self.shop.pk,
            'payment_method': PaymentMethod.UPI,
            'reference_number': 'UPI-EXP-1',
            'description': 'Shutter welding repair',
            'receipt': receipt_file,
            'idempotency_key': key,
        })
        self.assertEqual(resp.status_code, 302)
        tx = FinancialTransaction.objects.get(idempotency_key=key)
        self.assertEqual(tx.transaction_type, TransactionType.EXPENSE)
        self.assertEqual(tx.amount, Decimal('3450.75'))
        self.assertEqual(tx.created_by, self.owner)
        self.assertTrue(bool(tx.receipt))

        # Clean up uploaded test file
        if tx.receipt:
            tx.receipt.delete(save=False)

        # Duplicate submission with same key must NOT add a second expense
        self.client.post(reverse('finance:expense_create'), {
            'category': TransactionCategory.SHOP_REPAIRS,
            'amount': '3450.75',
            'transaction_date': str(self.today),
            'shop': self.shop.pk,
            'payment_method': PaymentMethod.UPI,
            'description': 'Shutter welding repair',
            'idempotency_key': key,
        })
        self.assertEqual(FinancialTransaction.objects.filter(idempotency_key=key).count(), 1)

    def test_transaction_list_detail_and_void_views(self):
        self.client.force_login(self.owner)

        inc = FinancialTransaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('5000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.CASH,
            description='Parking fee income',
            created_by=self.owner
        )
        exp = FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('1200.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.UPI,
            description='Common area electricity',
            created_by=self.owner
        )

        # List view
        list_resp = self.client.get(reverse('finance:transaction_list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'Parking fee income')
        self.assertContains(list_resp, 'Common area electricity')
        self.assertEqual(list_resp.context['summary']['available_balance'], Decimal('3800.00'))

        # Filter by expense only
        exp_resp = self.client.get(reverse('finance:transaction_list') + '?type=expense')
        self.assertContains(exp_resp, 'Common area electricity')
        self.assertNotContains(exp_resp, 'Parking fee income')

        # Detail view
        det_resp = self.client.get(reverse('finance:transaction_detail', kwargs={'pk': exp.pk}))
        self.assertEqual(det_resp.status_code, 200)
        self.assertContains(det_resp, 'Common area electricity')

        # Void view
        void_resp = self.client.post(reverse('finance:transaction_void', kwargs={'pk': exp.pk}), {
            'void_reason': 'Recorded wrong bill month'
        })
        self.assertEqual(void_resp.status_code, 302)
        exp.refresh_from_db()
        self.assertTrue(exp.is_void)
        self.assertEqual(exp.void_reason, 'Recorded wrong bill month')
        self.assertEqual(get_financial_summary()['available_balance'], Decimal('5000.00'))

    def test_invalid_amount_and_invalid_receipt_extension_rejected(self):
        self.client.force_login(self.owner)

        # Negative amount rejected
        neg_resp = self.client.post(reverse('finance:expense_create'), {
            'category': TransactionCategory.ELECTRICITY,
            'amount': '-100.00',
            'transaction_date': str(self.today),
            'payment_method': PaymentMethod.CASH,
            'idempotency_key': str(uuid.uuid4()),
        })
        self.assertEqual(neg_resp.status_code, 200)
        self.assertFormError(neg_resp.context['form'], 'amount', 'Amount must be greater than zero.')

        # Disallowed receipt file extension rejected
        bad_file = SimpleUploadedFile('malware.exe', b'MZ...', content_type='application/octet-stream')
        file_resp = self.client.post(reverse('finance:expense_create'), {
            'category': TransactionCategory.SHOP_REPAIRS,
            'amount': '500.00',
            'transaction_date': str(self.today),
            'payment_method': PaymentMethod.CASH,
            'receipt': bad_file,
            'idempotency_key': str(uuid.uuid4()),
        })
        self.assertEqual(file_resp.status_code, 200)
        self.assertTrue(file_resp.context['form'].errors.get('receipt'))

    def test_dashboard_displays_financial_summary(self):
        self.client.force_login(self.owner)
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('7500.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.UPI,
            description='Banner rental',
            created_by=self.owner
        )
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.PROPERTY_TAXES,
            amount=Decimal('2500.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Municipal tax',
            created_by=self.owner
        )
        FinancialTransaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('20000.00'),
            transaction_date=self.today,
            shop=self.shop,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Shop B-2 deposit',
            created_by=self.owner
        )

        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['finance_summary']['available_balance'], Decimal('5000.00'))
        self.assertEqual(resp.context['finance_summary']['total_expenses'], Decimal('2500.00'))
        self.assertEqual(resp.context['finance_summary']['security_deposits_liability'], Decimal('20000.00'))
        self.assertContains(resp, '5,000.00')
        self.assertContains(resp, '20,000.00')

