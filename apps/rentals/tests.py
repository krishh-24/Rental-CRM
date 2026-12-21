"""
Unit and integration tests for Rentals app (Shop, Tenant, and Lease management).
"""
import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
from apps.rentals.models import Lease, LeaseStatus, RentalStatus, Shop, Tenant


class ShopModelTests(TestCase):
    def setUp(self):
        self.shop = Shop.objects.create(
            name_or_number='Shop 101',
            description='Corner shop on ground floor',
            address='123 Market Road, City',
            monthly_rent=Decimal('15000.00'),
            rental_status=RentalStatus.VACANT,
            notes='Recently renovated'
        )

    def test_shop_creation(self):
        self.assertEqual(str(self.shop), 'Shop 101')
        self.assertEqual(self.shop.rental_status, RentalStatus.VACANT)
        self.assertIsNone(self.shop.active_lease)
        self.assertIsNone(self.shop.current_tenant)

    def test_unique_shop_name(self):
        with self.assertRaises(IntegrityError):
            Shop.objects.create(
                name_or_number='Shop 101',
                monthly_rent=Decimal('12000.00')
            )


class TenantModelTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            full_name='Ramesh Sharma',
            phone='9876543210',
            email='ramesh@example.com',
            address='45 Main Street',
            identification_details='Aadhaar: XXXX-XXXX-1234',
            notes='Runs grocery business'
        )

    def test_tenant_creation(self):
        self.assertEqual(str(self.tenant), 'Ramesh Sharma')
        self.assertFalse(self.tenant.is_archived)
        self.assertIsNone(self.tenant.archived_at)

    def test_tenant_archiving(self):
        self.tenant.archive()
        self.tenant.refresh_from_db()
        self.assertTrue(self.tenant.is_archived)
        self.assertIsNotNone(self.tenant.archived_at)

        self.tenant.unarchive()
        self.tenant.refresh_from_db()
        self.assertFalse(self.tenant.is_archived)
        self.assertIsNone(self.tenant.archived_at)


class LeaseModelTests(TestCase):
    def setUp(self):
        self.shop = Shop.objects.create(
            name_or_number='Shop 102',
            monthly_rent=Decimal('20000.00')
        )
        self.tenant = Tenant.objects.create(
            full_name='Pooja Patel',
            phone='9811122233'
        )
        self.today = timezone.now().date()

    def test_lease_creation_and_shop_status_sync(self):
        lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('20000.00'),
            security_deposit=Decimal('40000.00'),
            start_date=self.today,
            end_date=self.today + datetime.timedelta(days=365),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rental_status, RentalStatus.OCCUPIED)
        self.assertEqual(self.shop.active_lease, lease)
        self.assertEqual(self.shop.current_tenant, self.tenant)

    def test_overlapping_active_lease_prevention(self):
        Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('20000.00'),
            security_deposit=Decimal('40000.00'),
            start_date=self.today,
            status=LeaseStatus.ACTIVE
        )

        tenant2 = Tenant.objects.create(
            full_name='Second Tenant',
            phone='9998887776'
        )

        second_lease = Lease(
            shop=self.shop,
            tenant=tenant2,
            monthly_rent=Decimal('22000.00'),
            security_deposit=Decimal('44000.00'),
            start_date=self.today + datetime.timedelta(days=30),
            status=LeaseStatus.ACTIVE
        )

        with self.assertRaises(ValidationError):
            second_lease.clean()

    def test_invalid_dates(self):
        lease = Lease(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('20000.00'),
            start_date=self.today,
            end_date=self.today - datetime.timedelta(days=1),
            status=LeaseStatus.ACTIVE
        )
        with self.assertRaises(ValidationError):
            lease.clean()

    def test_terminate_lease_updates_shop_status(self):
        lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('20000.00'),
            security_deposit=Decimal('40000.00'),
            start_date=self.today,
            status=LeaseStatus.ACTIVE
        )
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rental_status, RentalStatus.OCCUPIED)

        lease.status = LeaseStatus.TERMINATED
        lease.save()

        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rental_status, RentalStatus.VACANT)


class RentalViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.owner = User.objects.create_owner(
            username='shop_owner',
            email='owner@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop 201',
            monthly_rent=Decimal('10000.00'),
            rental_status=RentalStatus.VACANT
        )
        self.tenant = Tenant.objects.create(
            full_name='Vikram Singh',
            phone='9876500000'
        )
        self.today = timezone.now().date()

    def test_anonymous_redirect(self):
        resp = self.client.get(reverse('rentals:shop_list'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp.url)

    def test_shop_crud_views(self):
        self.client.force_login(self.owner)

        # 1. Shop List
        resp = self.client.get(reverse('rentals:shop_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Shop 201')

        # 2. Shop Create
        resp = self.client.post(reverse('rentals:shop_create'), {
            'name_or_number': 'Shop 202',
            'description': 'Middle shop',
            'address': 'MG Road',
            'monthly_rent': '12500.00',
            'rental_status': RentalStatus.VACANT,
            'notes': 'Ready to lease'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Shop.objects.filter(name_or_number='Shop 202').exists())

        # 3. Shop Detail
        resp = self.client.get(reverse('rentals:shop_detail', kwargs={'pk': self.shop.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Shop 201')

        # 4. Shop Update
        resp = self.client.post(reverse('rentals:shop_update', kwargs={'pk': self.shop.pk}), {
            'name_or_number': 'Shop 201 Updated',
            'description': 'Updated description',
            'address': 'Updated address',
            'monthly_rent': '11000.00',
            'rental_status': RentalStatus.VACANT,
            'notes': ''
        })
        self.assertEqual(resp.status_code, 302)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.name_or_number, 'Shop 201 Updated')

        # 5. Shop Delete
        resp = self.client.post(reverse('rentals:shop_delete', kwargs={'pk': self.shop.pk}))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Shop.objects.filter(pk=self.shop.pk).exists())

    def test_tenant_crud_and_archive_views(self):
        self.client.force_login(self.owner)

        # 1. Tenant List
        resp = self.client.get(reverse('rentals:tenant_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Vikram Singh')

        # 2. Tenant Create
        resp = self.client.post(reverse('rentals:tenant_create'), {
            'full_name': 'Anita Roy',
            'phone': '9898989898',
            'email': 'anita@test.com',
            'address': 'Salt Lake',
            'identification_details': 'PAN: ABCDE1234F',
            'notes': ''
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Tenant.objects.filter(full_name='Anita Roy').exists())

        # 3. Tenant Detail
        resp = self.client.get(reverse('rentals:tenant_detail', kwargs={'pk': self.tenant.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Vikram Singh')

        # 4. Tenant Archive Toggle
        self.assertFalse(self.tenant.is_archived)
        resp = self.client.post(reverse('rentals:tenant_archive_toggle', kwargs={'pk': self.tenant.pk}))
        self.assertEqual(resp.status_code, 302)
        self.tenant.refresh_from_db()
        self.assertTrue(self.tenant.is_archived)

    def test_lease_create_and_validation_views(self):
        self.client.force_login(self.owner)

        # 1. Lease Create Valid
        resp = self.client.post(reverse('rentals:lease_create'), {
            'shop': self.shop.pk,
            'tenant': self.tenant.pk,
            'monthly_rent': '10000.00',
            'security_deposit': '20000.00',
            'start_date': str(self.today),
            'end_date': str(self.today + datetime.timedelta(days=365)),
            'rent_due_day': 1,
            'status': LeaseStatus.ACTIVE
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Lease.objects.filter(shop=self.shop, status=LeaseStatus.ACTIVE).exists())

        # 2. Lease Create Duplicate Active (Should fail)
        tenant2 = Tenant.objects.create(full_name='Other Tenant', phone='1234567890')
        resp = self.client.post(reverse('rentals:lease_create'), {
            'shop': self.shop.pk,
            'tenant': tenant2.pk,
            'monthly_rent': '11000.00',
            'security_deposit': '22000.00',
            'start_date': str(self.today),
            'rent_due_day': 1,
            'status': LeaseStatus.ACTIVE
        })
        self.assertEqual(resp.status_code, 200)  # form invalid re-renders
        self.assertFormError(resp.context['form'], None, 'This shop already has an active lease.')
