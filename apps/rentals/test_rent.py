"""
Unit and integration tests for Rent Management (Charges, Payments, and Income Tracking).
"""
import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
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
from apps.rentals.services import generate_monthly_rent_charges


class RentChargeModelTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.billing_month = self.today.replace(day=1)
        self.shop = Shop.objects.create(
            name_or_number='Shop 301',
            monthly_rent=Decimal('15000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant = Tenant.objects.create(
            full_name='Aarav Gupta',
            phone='9876543211'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('15000.00'),
            security_deposit=Decimal('30000.00'),
            start_date=self.billing_month,
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )

    def test_rent_charge_creation(self):
        due_date = self.today + datetime.timedelta(days=10)
        charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.billing_month,
            due_date=due_date,
            amount_due=Decimal('15000.00')
        )
        self.assertEqual(charge.amount_due, Decimal('15000.00'))
        self.assertEqual(charge.amount_paid, Decimal('0.00'))
        self.assertEqual(charge.pending_amount, Decimal('15000.00'))
        self.assertEqual(charge.status, PaymentStatus.PENDING)

    def test_duplicate_charge_prevention(self):
        due_date = self.today + datetime.timedelta(days=10)
        RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.billing_month,
            due_date=due_date,
            amount_due=Decimal('15000.00')
        )
        duplicate = RentCharge(
            lease=self.lease,
            billing_month=self.billing_month,
            due_date=due_date,
            amount_due=Decimal('15000.00')
        )
        with self.assertRaises((IntegrityError, ValidationError)):
            duplicate.clean()
            duplicate.save()

    def test_overdue_status_detection(self):
        past_due = self.today - datetime.timedelta(days=5)
        past_month = (self.billing_month - datetime.timedelta(days=1)).replace(day=1)
        charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=past_month,
            due_date=past_due,
            amount_due=Decimal('15000.00')
        )
        charge.update_status()
        self.assertEqual(charge.status, PaymentStatus.OVERDUE)


class RentPaymentModelTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.shop = Shop.objects.create(
            name_or_number='Shop 302',
            monthly_rent=Decimal('20000.00')
        )
        self.tenant = Tenant.objects.create(
            full_name='Bhavna Shah',
            phone='9822233344'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('20000.00'),
            start_date=self.today.replace(day=1),
            rent_due_day=10,
            status=LeaseStatus.ACTIVE
        )
        self.charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=10),
            amount_due=Decimal('20000.00')
        )

    def test_full_payment(self):
        payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=datetime.date(2026, 11, 4),
            amount=Decimal('20000.00'),
            payment_method=PaymentMethod.UPI,
            reference_number='UPI123456789'
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('20000.00'))
        self.assertEqual(self.charge.pending_amount, Decimal('0.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PAID)

    def test_partial_payment(self):
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=datetime.date(2026, 11, 5),
            amount=Decimal('12000.00'),
            payment_method=PaymentMethod.BANK_TRANSFER
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('12000.00'))
        self.assertEqual(self.charge.pending_amount, Decimal('8000.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PARTIALLY_PAID)

    def test_multiple_partial_payments(self):
        # 1st payment: 8,000
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=datetime.date(2026, 11, 2),
            amount=Decimal('8000.00'),
            payment_method=PaymentMethod.CASH
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('8000.00'))
        self.assertEqual(self.charge.pending_amount, Decimal('12000.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PARTIALLY_PAID)

        # 2nd payment: 7,000
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=datetime.date(2026, 11, 6),
            amount=Decimal('7000.00'),
            payment_method=PaymentMethod.UPI
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('15000.00'))
        self.assertEqual(self.charge.pending_amount, Decimal('5000.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PARTIALLY_PAID)

        # 3rd payment: 5,000 (completes the rent)
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=datetime.date(2026, 11, 9),
            amount=Decimal('5000.00'),
            payment_method=PaymentMethod.CASH
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('20000.00'))
        self.assertEqual(self.charge.pending_amount, Decimal('0.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PAID)

    def test_void_payment_audit_trail(self):
        payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=datetime.date(2026, 11, 5),
            amount=Decimal('20000.00'),
            payment_method=PaymentMethod.CASH
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.status, PaymentStatus.PAID)

        # Void payment with reason
        payment.void(reason='Recorded cash payment by mistake')
        payment.refresh_from_db()
        self.assertTrue(payment.is_void)
        self.assertEqual(payment.void_reason, 'Recorded cash payment by mistake')
        self.assertIsNotNone(payment.voided_at)

        # Charge recalculates without the voided payment
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('0.00'))
        self.assertEqual(self.charge.pending_amount, Decimal('20000.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PENDING)


class RentGenerationServiceTests(TestCase):
    def setUp(self):
        self.shop1 = Shop.objects.create(name_or_number='Shop 401', monthly_rent=Decimal('10000.00'))
        self.shop2 = Shop.objects.create(name_or_number='Shop 402', monthly_rent=Decimal('12000.00'))
        self.tenant1 = Tenant.objects.create(full_name='Tenant One', phone='1111111111')
        self.tenant2 = Tenant.objects.create(full_name='Tenant Two', phone='2222222222')

        self.lease1 = Lease.objects.create(
            shop=self.shop1,
            tenant=self.tenant1,
            monthly_rent=Decimal('10000.00'),
            start_date=datetime.date(2026, 1, 1),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.lease2 = Lease.objects.create(
            shop=self.shop2,
            tenant=self.tenant2,
            monthly_rent=Decimal('12000.00'),
            start_date=datetime.date(2026, 1, 1),
            rent_due_day=10,
            status=LeaseStatus.TERMINATED  # Not active!
        )

    def test_generate_charges_only_for_active_leases(self):
        created_count, skipped_count = generate_monthly_rent_charges(year=2026, month=11)
        self.assertEqual(created_count, 1)
        self.assertEqual(skipped_count, 0)
        self.assertTrue(RentCharge.objects.filter(lease=self.lease1, billing_month=datetime.date(2026, 11, 1)).exists())
        self.assertFalse(RentCharge.objects.filter(lease=self.lease2, billing_month=datetime.date(2026, 11, 1)).exists())

    def test_generate_charges_idempotent(self):
        # First run creates 1 charge
        created_count, skipped_count = generate_monthly_rent_charges(year=2026, month=11)
        self.assertEqual(created_count, 1)

        # Second run skips without duplication
        created_count, skipped_count = generate_monthly_rent_charges(year=2026, month=11)
        self.assertEqual(created_count, 0)
        self.assertEqual(skipped_count, 1)
        self.assertEqual(RentCharge.objects.filter(lease=self.lease1).count(), 1)


class RentViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.owner = User.objects.create_owner(
            username='finance_owner',
            email='finance@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(name_or_number='Shop 501', monthly_rent=Decimal('18000.00'))
        self.tenant = Tenant.objects.create(full_name='Chetan Bhagat', phone='9988776655')
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('18000.00'),
            start_date=datetime.date(2026, 1, 1),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=datetime.date(2026, 11, 1),
            due_date=datetime.date(2026, 11, 5),
            amount_due=Decimal('18000.00')
        )

    def test_rent_charges_list_view(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('rentals:rent_charge_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Shop 501')
        self.assertContains(resp, 'Chetan Bhagat')
        self.assertContains(resp, '18,000')

    def test_record_payment_view(self):
        self.client.force_login(self.owner)
        resp = self.client.post(reverse('rentals:rent_payment_create', kwargs={'charge_pk': self.charge.pk}), {
            'payment_date': '2026-11-04',
            'amount': '10000.00',
            'payment_method': PaymentMethod.UPI,
            'reference_number': 'UPI999888',
            'notes': 'First partial payment'
        })
        self.assertEqual(resp.status_code, 302)
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.amount_paid, Decimal('10000.00'))
        self.assertEqual(self.charge.status, PaymentStatus.PARTIALLY_PAID)

    def test_generate_charges_view(self):
        self.client.force_login(self.owner)
        resp = self.client.post(reverse('rentals:generate_rent_charges'), {
            'month': '2026-12'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(RentCharge.objects.filter(lease=self.lease, billing_month=datetime.date(2026, 12, 1)).exists())
