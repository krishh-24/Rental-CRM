"""
Automated tests for the Financial Dashboard.

Verifies:
1. Summary cards calculation:
   - Total available balance (from ledger formula: Opening Balance + Actual Income - Actual Expenses).
   - Total income received this month.
   - Total expenses this month.
   - Pending rent (from active rent charges).
   - Occupied shops count.
   - Vacant shops count.
2. Filters:
   - Today
   - This month
   - This year
   - Custom date range
3. Charts data:
   - Monthly income versus expenses.
   - Income distribution by shop.
   - Expense distribution by category.
   - Monthly financial balance trend.
4. Additional sections:
   - Recent transactions.
   - Pending rent payments.
   - Overdue tenants.
   - Shop occupancy overview.
   - Upcoming rent due dates.
5. Exact Decimal accuracy and prevention of hardcoded sample data.
"""
import datetime
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
from apps.finance.models import (
    Transaction,
    TransactionCategory,
    TransactionType,
)
from apps.finance.services import (
    get_dashboard_analytics,
    set_opening_balance,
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


class DashboardAnalyticsServiceTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.first_of_this_month = self.today.replace(day=1)
        self.owner = User.objects.create_owner(
            username='dash_owner',
            email='dash@rentals.com',
            password='Password123#'
        )

        # Create shops
        self.shop1 = Shop.objects.create(
            name_or_number='Shop 101',
            monthly_rent=Decimal('15000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.shop2 = Shop.objects.create(
            name_or_number='Shop 102',
            monthly_rent=Decimal('20000.00'),
            rental_status=RentalStatus.VACANT
        )

        # Create tenant and lease for shop 1
        self.tenant1 = Tenant.objects.create(
            full_name='Vikram Malhotra',
            phone='9811198111'
        )
        self.lease1 = Lease.objects.create(
            shop=self.shop1,
            tenant=self.tenant1,
            monthly_rent=Decimal('15000.00'),
            security_deposit=Decimal('30000.00'),
            start_date=self.first_of_this_month,
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )

        # Create rent charge for this month
        self.charge1 = RentCharge.objects.create(
            lease=self.lease1,
            billing_month=self.first_of_this_month,
            due_date=self.first_of_this_month + datetime.timedelta(days=4),
            amount_due=Decimal('15000.00')
        )

        # Set opening balance: 50,000.00
        set_opening_balance(
            amount=Decimal('50000.00'),
            as_of_date=self.first_of_this_month,
            notes='Initial balance',
            user=self.owner
        )

    def test_summary_cards_calculations(self):
        """Test the 6 summary cards calculations."""
        # 1. Record partial rent payment this month: 10,000.00
        RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        # Pending rent on charge1 is now 5,000.00

        # 2. Record other business income this month: 2,500.00
        Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('2500.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.CASH,
            description='Advertisement hoarding',
            created_by=self.owner
        )

        # 3. Record expense this month: 3,200.00
        Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('3200.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Plumbing fixture repair',
            created_by=self.owner
        )

        analytics = get_dashboard_analytics(period='this_month')

        # 1. Total available balance = 50,000 + (10,000 + 2,500) - 3,200 = 59,300.00
        self.assertEqual(analytics['total_available_balance'], Decimal('59300.00'))

        # 2. Total income received this month = 10,000 + 2,500 = 12,500.00
        self.assertEqual(analytics['total_income_this_month'], Decimal('12500.00'))

        # 3. Total expenses this month = 3,200.00
        self.assertEqual(analytics['total_expenses_this_month'], Decimal('3200.00'))

        # 4. Pending rent = 5,000.00
        self.assertEqual(analytics['pending_rent'], Decimal('5000.00'))

        # 5. Total occupied shops = 1
        self.assertEqual(analytics['total_occupied_shops'], 1)

        # 6. Total vacant shops = 1
        self.assertEqual(analytics['total_vacant_shops'], 1)

    def test_filter_timeframes(self):
        """Test analytics filtering by today, this_month, this_year, and custom range."""
        past_date = self.today - datetime.timedelta(days=40)
        # Old transaction from last month
        Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.MISC_INCOME,
            amount=Decimal('1000.00'),
            transaction_date=past_date,
            payment_method=PaymentMethod.CASH,
            description='Past scrap sale',
            created_by=self.owner
        )

        # Today's transaction
        Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.MISC_INCOME,
            amount=Decimal('500.00'),
            transaction_date=self.today,
            payment_method=PaymentMethod.CASH,
            description='Today parking',
            created_by=self.owner
        )

        today_analytics = get_dashboard_analytics(period='today')
        self.assertEqual(today_analytics['filtered_income'], Decimal('500.00'))

        all_analytics = get_dashboard_analytics(period='this_year')
        self.assertGreaterEqual(all_analytics['filtered_income'], Decimal('1500.00'))

        # Custom date range
        custom_analytics = get_dashboard_analytics(
            period='custom',
            date_from=past_date - datetime.timedelta(days=1),
            date_to=past_date + datetime.timedelta(days=1)
        )
        self.assertEqual(custom_analytics['filtered_income'], Decimal('1000.00'))

    def test_charts_data_structure(self):
        """Verify that chart datasets are structured accurately for Chart.js."""
        # Add income and expense
        RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('15000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )
        Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('1800.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.UPI,
            description='Power bill',
            created_by=self.owner
        )

        analytics = get_dashboard_analytics(period='this_month')

        # 1. Monthly income vs expenses chart
        chart_inc_exp = analytics['chart_monthly_income_expense']
        self.assertIn('labels', chart_inc_exp)
        self.assertIn('income', chart_inc_exp)
        self.assertIn('expenses', chart_inc_exp)
        self.assertTrue(len(chart_inc_exp['labels']) >= 6)

        # 2. Income distribution by shop
        chart_shop = analytics['chart_income_by_shop']
        self.assertIn('labels', chart_shop)
        self.assertIn('data', chart_shop)
        self.assertIn('Shop 101', chart_shop['labels'])

        # 3. Expense distribution by category
        chart_exp = analytics['chart_expense_by_category']
        self.assertIn('labels', chart_exp)
        self.assertIn('data', chart_exp)
        self.assertIn('Electricity', chart_exp['labels'])

        # 4. Monthly financial balance trend
        chart_trend = analytics['chart_balance_trend']
        self.assertIn('labels', chart_trend)
        self.assertIn('data', chart_trend)
        self.assertEqual(len(chart_trend['labels']), len(chart_trend['data']))

    def test_additional_sections_data(self):
        """Verify recent transactions, pending rent, overdue tenants, shop occupancy, and upcoming due dates."""
        # Overdue charge
        past_due = self.today - datetime.timedelta(days=10)
        overdue_charge = RentCharge.objects.create(
            lease=self.lease1,
            billing_month=self.first_of_this_month - datetime.timedelta(days=30),
            due_date=past_due,
            amount_due=Decimal('15000.00'),
            status=PaymentStatus.OVERDUE
        )

        analytics = get_dashboard_analytics()

        # Recent transactions list
        self.assertIn('recent_transactions', analytics)

        # Pending rent payments list
        self.assertIn('pending_rent_charges', analytics)
        pending_ids = [c.pk for c in analytics['pending_rent_charges']]
        self.assertIn(self.charge1.pk, pending_ids)
        self.assertIn(overdue_charge.pk, pending_ids)

        # Overdue tenants list
        self.assertIn('overdue_charges', analytics)
        overdue_ids = [c.pk for c in analytics['overdue_charges']]
        self.assertIn(overdue_charge.pk, overdue_ids)

        # Shop occupancy overview list
        self.assertIn('shop_occupancy_list', analytics)
        self.assertEqual(len(analytics['shop_occupancy_list']), 2)

        # Upcoming rent due dates
        self.assertIn('upcoming_rent_charges', analytics)


class DashboardViewIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='view_dash_owner',
            email='viewdash@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop G-1',
            monthly_rent=Decimal('18000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.tenant = Tenant.objects.create(
            full_name='Pooja Hegde',
            phone='9922334455'
        )
        self.lease = Lease.objects.create(
            shop=self.shop,
            tenant=self.tenant,
            monthly_rent=Decimal('18000.00'),
            start_date=self.today.replace(day=1),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.charge = RentCharge.objects.create(
            lease=self.lease,
            billing_month=self.today.replace(day=1),
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('18000.00')
        )
        set_opening_balance(
            amount=Decimal('80000.00'),
            as_of_date=self.today.replace(day=1),
            notes='Initial funds',
            user=self.owner
        )

    def test_dashboard_requires_login(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 302)

    def test_dashboard_renders_cards_charts_and_sections(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)

        # Verify summary cards present in response
        self.assertContains(resp, 'Available Balance')
        self.assertContains(resp, 'Income This Month')
        self.assertContains(resp, 'Expenses This Month')
        self.assertContains(resp, 'Pending Rent')
        self.assertContains(resp, 'Occupied Shops')
        self.assertContains(resp, 'Vacant Shops')

        # Verify Chart.js canvas elements present
        self.assertContains(resp, 'id="monthlyIncomeExpenseChart"')
        self.assertContains(resp, 'id="incomeByShopChart"')
        self.assertContains(resp, 'id="expenseByCategoryChart"')
        self.assertContains(resp, 'id="balanceTrendChart"')

        # Verify filter controls present
        self.assertContains(resp, 'Today')
        self.assertContains(resp, 'This Month')
        self.assertContains(resp, 'This Year')
        self.assertContains(resp, 'Custom')

        # Verify additional sections present
        self.assertContains(resp, 'Recent Transactions')
        self.assertContains(resp, 'Pending Rent Payments')
        self.assertContains(resp, 'Shop Occupancy Overview')

    def test_dashboard_filtering_query_params(self):
        self.client.force_login(self.owner)

        # Filter by today
        resp_today = self.client.get(reverse('dashboard') + '?period=today')
        self.assertEqual(resp_today.status_code, 200)

        # Filter by this year
        resp_year = self.client.get(reverse('dashboard') + '?period=this_year')
        self.assertEqual(resp_year.status_code, 200)

        # Filter by custom date
        resp_custom = self.client.get(reverse('dashboard') + f'?period=custom&date_from={self.today}&date_to={self.today}')
        self.assertEqual(resp_custom.status_code, 200)
