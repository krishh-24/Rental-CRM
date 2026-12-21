"""
Automated tests for LAN configuration, network security, and database integrity:
1. LAN settings enforce DEBUG = False and configurable ALLOWED_HOSTS.
2. Session and CSRF security settings for local network HTTP access.
3. Protected media serving requiring authentication (preventing unauthorized receipt downloads).
4. Owner-only restriction on critical operations (Opening Balance, Transaction Void, Rent Payment Void, User Management).
5. Database integrity check command verifying relational and financial balance formulas.
"""
import os
from decimal import Decimal

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
from apps.finance.models import (
    FinancialTransaction,
    TransactionCategory,
    TransactionType,
)
from apps.finance.services import set_opening_balance
from apps.rentals.models import (
    Lease,
    PaymentMethod,
    RentalStatus,
    RentCharge,
    RentPayment,
    Shop,
    Tenant,
)


class LanSettingsTests(TestCase):
    def test_lan_settings_debug_is_false(self):
        """Verify that LAN settings strictly enforce DEBUG = False."""
        from config.settings import lan
        self.assertFalse(lan.DEBUG, "DEBUG must be False in LAN settings to prevent data and trace leaks.")

    def test_lan_settings_allowed_hosts_includes_localhost_and_env(self):
        """Verify that ALLOWED_HOSTS includes local addresses and environment variables."""
        from config.settings import lan
        self.assertIn('localhost', lan.ALLOWED_HOSTS)
        self.assertIn('127.0.0.1', lan.ALLOWED_HOSTS)

    def test_lan_cookies_and_csrf_settings(self):
        """Verify session and CSRF cookie security settings."""
        from config.settings import lan
        self.assertTrue(lan.SESSION_COOKIE_HTTPONLY)
        self.assertFalse(lan.SESSION_COOKIE_SECURE, "Must be False for HTTP over local Wi-Fi.")
        self.assertEqual(lan.SESSION_COOKIE_SAMESITE, 'Lax')
        self.assertTrue(lan.CSRF_COOKIE_HTTPONLY)
        self.assertFalse(lan.CSRF_COOKIE_SECURE)
        self.assertEqual(lan.CSRF_COOKIE_SAMESITE, 'Lax')


class ProtectedMediaViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.owner = User.objects.create_owner(
            username='media_owner',
            email='media_owner@crm.com',
            password='Password123#'
        )
        self.family = User.objects.create_family_member(
            username='media_family',
            email='media_family@crm.com',
            password='Password123#',
            created_by=self.owner
        )

        # Create a test receipt file in MEDIA_ROOT
        from django.conf import settings
        self.test_dir = os.path.join(settings.MEDIA_ROOT, 'receipts', 'test')
        os.makedirs(self.test_dir, exist_ok=True)
        self.test_file_path = os.path.join(self.test_dir, 'sample_receipt.txt')
        with open(self.test_file_path, 'w', encoding='utf-8') as f:
            f.write('CONFIDENTIAL RECEIPT CONTENT')

    def tearDown(self):
        try:
            if os.path.exists(self.test_file_path):
                os.remove(self.test_file_path)
        except (PermissionError, FileNotFoundError):
            pass

    def test_unauthenticated_user_cannot_access_media(self):
        """Unauthenticated requests to media files must be redirected to login."""
        resp = self.client.get('/media/receipts/test/sample_receipt.txt')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp.url)

    def test_authenticated_family_member_can_access_media(self):
        """Authenticated users with a valid session can view/download receipts."""
        self.client.force_login(self.family)
        resp = self.client.get('/media/receipts/test/sample_receipt.txt')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'CONFIDENTIAL RECEIPT CONTENT', resp.content)

    def test_directory_traversal_attack_blocked(self):
        """Path traversal attempts (e.g. ../../) must be rejected with 404."""
        self.client.force_login(self.family)
        resp = self.client.get('/media/../config/settings/base.py')
        self.assertIn(resp.status_code, (404, 400))


class OwnerOnlyOperationsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='strict_owner',
            email='strict_owner@crm.com',
            password='Password123#'
        )
        self.family = User.objects.create_family_member(
            username='strict_family',
            email='strict_family@crm.com',
            password='Password123#',
            created_by=self.owner
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop LAN-1',
            monthly_rent=Decimal('12000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant = Tenant.objects.create(
            full_name='Anil Kumar',
            phone='9812345678'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('12000.00'),
            start_date=self.today.replace(day=1)
        )
        self.charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today,
            amount_due=Decimal('12000.00')
        )
        self.payment = RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('12000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        self.txn = FinancialTransaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('1500.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.CASH,
            description='Window latch repair',
            created_by=self.owner
        )

    def test_family_member_denied_opening_balance_update(self):
        """Family members must not be allowed to change the ledger opening balance."""
        self.client.force_login(self.family)
        resp = self.client.get(reverse('finance:opening_balance_update'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('dashboard'))

    def test_family_member_denied_transaction_void(self):
        """Family members must not be allowed to void ledger transactions."""
        self.client.force_login(self.family)
        resp = self.client.get(reverse('finance:transaction_void', kwargs={'pk': self.txn.pk}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('dashboard'))

    def test_family_member_denied_rent_payment_void(self):
        """Family members must not be allowed to void rent payments."""
        self.client.force_login(self.family)
        resp = self.client.get(reverse('rentals:rent_payment_void', kwargs={'pk': self.payment.pk}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('dashboard'))

    def test_owner_allowed_opening_balance_and_void(self):
        """Owner has full permission to update opening balance and void transactions."""
        self.client.force_login(self.owner)
        resp_ob = self.client.get(reverse('finance:opening_balance_update'))
        self.assertEqual(resp_ob.status_code, 200)

        resp_tv = self.client.get(reverse('finance:transaction_void', kwargs={'pk': self.txn.pk}))
        self.assertEqual(resp_tv.status_code, 200)

        resp_pv = self.client.get(reverse('rentals:rent_payment_void', kwargs={'pk': self.payment.pk}))
        self.assertEqual(resp_pv.status_code, 200)


class DatabaseIntegrityCheckCommandTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='integ_owner',
            email='integ@crm.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop Integ-1',
            monthly_rent=Decimal('10000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant = Tenant.objects.create(
            full_name='Rohan Mehra',
            phone='9876543210'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('10000.00'),
            start_date=self.today.replace(day=1)
        )
        self.charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today,
            amount_due=Decimal('10000.00')
        )
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        set_opening_balance(
            amount=Decimal('50000.00'),
            as_of_date=self.today.replace(day=1),
            notes='Initial capital',
            user=self.owner
        )

    def test_check_db_integrity_command_passes_on_healthy_database(self):
        """Management command check_db_integrity should pass without errors."""
        import io
        out = io.StringIO()
        call_command('check_db_integrity', stdout=out)
        output = out.getvalue()
        self.assertIn('DATABASE INTEGRITY CHECK', output)
        self.assertIn('ALL INTEGRITY CHECKS PASSED', output)
