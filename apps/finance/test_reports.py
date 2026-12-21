"""
Comprehensive tests for Financial Reports:
1. Monthly income report
2. Monthly expense report
3. Yearly income and expense report
4. Shop-wise rental income report
5. Tenant-wise payment history
6. Pending rent report
7. Expense category report
8. Complete transaction statement
9. Security deposit outstanding report

Plus:
- Filters (date range, shop, type)
- Export to Excel (.xlsx) and PDF (.pdf)
- Subtotals, grand totals, and INR calculations
- Verification that rent due is never treated as actual income
"""
import datetime
import io
from decimal import Decimal

import openpyxl
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import User
from apps.finance.models import (
    Transaction,
    TransactionCategory,
    TransactionType,
)
from apps.finance.reports import (
    get_expense_category_report,
    get_monthly_expense_report,
    get_monthly_income_report,
    get_pending_rent_report,
    get_security_deposit_report,
    get_shop_rental_income_report,
    get_tenant_payment_history_report,
    get_transaction_statement_report,
    get_yearly_income_expense_report,
)
from apps.finance.services import set_opening_balance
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


class FinancialReportsLogicTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.cur_year = self.today.year
        self.cur_month = self.today.month
        self.first_of_this_month = self.today.replace(day=1)

        self.owner = User.objects.create_owner(
            username='report_owner',
            email='reports@rentals.com',
            password='Password123#'
        )

        # 2 Shops
        self.shop1 = Shop.objects.create(
            name_or_number='Shop A-101',
            monthly_rent=Decimal('20000.00'),
            rental_status=RentalStatus.OCCUPIED
        )
        self.shop2 = Shop.objects.create(
            name_or_number='Shop B-202',
            monthly_rent=Decimal('15000.00'),
            rental_status=RentalStatus.OCCUPIED
        )

        # 2 Tenants
        self.tenant1 = Tenant.objects.create(
            full_name='Rajesh Sharma',
            phone='9810098100'
        )
        self.tenant2 = Tenant.objects.create(
            full_name='Amit Verma',
            phone='9820098200'
        )

        # 2 Leases
        self.lease1 = Lease.objects.create(
            shop=self.shop1,
            tenant=self.tenant1,
            monthly_rent=Decimal('20000.00'),
            security_deposit=Decimal('40000.00'),
            start_date=self.first_of_this_month - datetime.timedelta(days=60),
            rent_due_day=5,
            status=LeaseStatus.ACTIVE
        )
        self.lease2 = Lease.objects.create(
            shop=self.shop2,
            tenant=self.tenant2,
            monthly_rent=Decimal('15000.00'),
            security_deposit=Decimal('30000.00'),
            start_date=self.first_of_this_month - datetime.timedelta(days=30),
            rent_due_day=10,
            status=LeaseStatus.ACTIVE
        )

        # Opening balance
        set_opening_balance(
            amount=Decimal('100000.00'),
            as_of_date=self.first_of_this_month - datetime.timedelta(days=90),
            notes='Initial capital',
            user=self.owner
        )

        # Rent Charges:
        # Shop 1: 20,000 due, paid 15,000 (pending 5,000)
        self.charge1 = RentCharge.objects.create(
            lease=self.lease1,
            billing_month=self.first_of_this_month,
            due_date=self.first_of_this_month + datetime.timedelta(days=4),
            amount_due=Decimal('20000.00')
        )
        self.payment1 = RentPayment.objects.create(
            rent_charge=self.charge1,
            payment_date=self.today,
            amount=Decimal('15000.00'),
            payment_method=PaymentMethod.UPI,
            reference_number='UPI-SH1-001',
            recorded_by=self.owner
        )

        # Shop 2: 15,000 due, paid 0 (overdue / pending 15,000)
        self.charge2 = RentCharge.objects.create(
            lease=self.lease2,
            billing_month=self.first_of_this_month - datetime.timedelta(days=30),
            due_date=self.today - datetime.timedelta(days=10),
            amount_due=Decimal('15000.00'),
            status=PaymentStatus.OVERDUE
        )

        # Other Income: 5,000
        self.income_other = Transaction.objects.create(
            transaction_type=TransactionType.INCOME,
            category=TransactionCategory.OTHER_BUSINESS_INCOME,
            amount=Decimal('5000.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Kiosk stall sublease',
            created_by=self.owner
        )

        # Expenses: Shop Repairs (3,500), Electricity (1,500)
        self.exp_repair = Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.SHOP_REPAIRS,
            amount=Decimal('3500.00'),
            transaction_date=self.today,
            shop=self.shop1,
            payment_method=PaymentMethod.CASH,
            description='Roof waterproofing',
            created_by=self.owner
        )
        self.exp_elec = Transaction.objects.create(
            transaction_type=TransactionType.EXPENSE,
            category=TransactionCategory.ELECTRICITY,
            amount=Decimal('1500.00'),
            transaction_date=self.today,
            shop=self.shop2,
            payment_method=PaymentMethod.UPI,
            description='Common area electricity',
            created_by=self.owner
        )

        # Security Deposit: 40,000 received for Shop 1 (Liability, not revenue)
        self.sec_dep = Transaction.objects.create(
            transaction_type=TransactionType.LIABILITY,
            category=TransactionCategory.SECURITY_DEPOSIT,
            amount=Decimal('40000.00'),
            transaction_date=self.first_of_this_month - datetime.timedelta(days=60),
            shop=self.shop1,
            payment_method=PaymentMethod.BANK_TRANSFER,
            description='Shop 1 lease deposit',
            created_by=self.owner
        )

    def test_monthly_income_report_calculations(self):
        """1. Monthly Income Report must show received income only (not rent due)."""
        data = get_monthly_income_report(
            date_from=self.first_of_this_month,
            date_to=self.today
        )
        # Total actual income = 15,000 (rent received) + 5,000 (other income) = 20,000.00
        # The 20,000 rent due from charge2 or unpaid 5,000 from charge1 must NOT be counted!
        self.assertEqual(data['total_income'], Decimal('20000.00'))
        self.assertEqual(len(data['items']), 2)

    def test_monthly_expense_report_calculations(self):
        """2. Monthly Expense Report must aggregate actual expenses paid."""
        data = get_monthly_expense_report(
            date_from=self.first_of_this_month,
            date_to=self.today
        )
        # Total expenses = 3,500 (repairs) + 1,500 (electricity) = 5,000.00
        self.assertEqual(data['total_expenses'], Decimal('5000.00'))
        self.assertEqual(len(data['items']), 2)

    def test_yearly_income_and_expense_report(self):
        """3. Yearly Income and Expense Report must provide monthly comparisons and net margin."""
        data = get_yearly_income_expense_report(year=self.cur_year)
        self.assertEqual(data['year'], self.cur_year)
        self.assertEqual(len(data['months']), 12)
        self.assertGreaterEqual(data['total_income'], Decimal('20000.00'))
        self.assertGreaterEqual(data['total_expenses'], Decimal('5000.00'))
        self.assertEqual(data['net_operating_income'], data['total_income'] - data['total_expenses'])

    def test_shop_rental_income_report(self):
        """4. Shop-wise Rental Income Report must calculate billed, collected, pending per shop."""
        data = get_shop_rental_income_report()
        # Find Shop 1 row
        shop1_row = next(r for r in data['shops'] if r['shop_id'] == self.shop1.pk)
        self.assertEqual(shop1_row['total_billed'], Decimal('20000.00'))
        self.assertEqual(shop1_row['total_collected'], Decimal('15000.00'))
        self.assertEqual(shop1_row['pending_rent'], Decimal('5000.00'))

        # Find Shop 2 row
        shop2_row = next(r for r in data['shops'] if r['shop_id'] == self.shop2.pk)
        self.assertEqual(shop2_row['total_billed'], Decimal('15000.00'))
        self.assertEqual(shop2_row['total_collected'], Decimal('0.00'))
        self.assertEqual(shop2_row['pending_rent'], Decimal('15000.00'))

        # Overall totals
        self.assertEqual(data['grand_total_collected'], Decimal('15000.00'))
        self.assertEqual(data['grand_total_pending'], Decimal('20000.00'))

    def test_tenant_wise_payment_history(self):
        """5. Tenant-wise payment history report."""
        data = get_tenant_payment_history_report(tenant_id=self.tenant1.pk)
        self.assertEqual(len(data['payments']), 1)
        self.assertEqual(data['payments'][0]['amount'], Decimal('15000.00'))
        self.assertEqual(data['total_paid'], Decimal('15000.00'))

    def test_pending_rent_report(self):
        """6. Pending rent report must list overdue and pending charges with days overdue."""
        data = get_pending_rent_report()
        self.assertEqual(len(data['charges']), 2)
        self.assertEqual(data['total_pending_amount'], Decimal('20000.00'))

        # Check overdue charge
        overdue_entry = next(c for c in data['charges'] if c['status'] == PaymentStatus.OVERDUE)
        self.assertGreater(overdue_entry['days_overdue'], 0)
        self.assertEqual(overdue_entry['pending_amount'], Decimal('15000.00'))

    def test_expense_category_report(self):
        """7. Expense Category Report must group by category and calculate percentages."""
        data = get_expense_category_report()
        # Total expenses: 3,500 + 1,500 = 5,000.00
        self.assertEqual(data['total_expenses'], Decimal('5000.00'))
        repairs_cat = next(c for c in data['categories'] if c['category'] == TransactionCategory.SHOP_REPAIRS)
        self.assertEqual(repairs_cat['total_amount'], Decimal('3500.00'))
        self.assertEqual(repairs_cat['percentage'], 70.0)

        elec_cat = next(c for c in data['categories'] if c['category'] == TransactionCategory.ELECTRICITY)
        self.assertEqual(elec_cat['total_amount'], Decimal('1500.00'))
        self.assertEqual(elec_cat['percentage'], 30.0)

    def test_transaction_statement_report(self):
        """8. Complete Transaction Statement with running balances and opening balance."""
        data = get_transaction_statement_report()
        self.assertIn('statement_rows', data)
        self.assertEqual(data['opening_balance'], Decimal('100000.00'))
        # Formula: Opening 100k + 15k rent + 5k other - 3.5k repair - 1.5k elec = 115,000 available balance
        self.assertEqual(data['closing_balance'], Decimal('115000.00'))
        self.assertEqual(data['total_inflow'], Decimal('20000.00'))
        self.assertEqual(data['total_outflow'], Decimal('5000.00'))

    def test_security_deposit_outstanding_report(self):
        """9. Security deposit outstanding report tracks liabilities held."""
        data = get_security_deposit_report()
        self.assertEqual(data['total_liability_held'], Decimal('40000.00'))
        self.assertEqual(len(data['deposits']), 1)
        self.assertEqual(data['deposits'][0]['shop_name'], 'Shop A-101')
        self.assertEqual(data['deposits'][0]['net_held'], Decimal('40000.00'))


class FinancialReportViewAndExportTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.today = timezone.localdate()
        self.owner = User.objects.create_owner(
            username='export_owner',
            email='export@rentals.com',
            password='Password123#'
        )
        self.shop = Shop.objects.create(
            name_or_number='Shop Exp-1',
            monthly_rent=Decimal('10000.00')
        )
        self.tenant = Tenant.objects.create(
            full_name='Suresh Raina',
            phone='9899989990'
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
            due_date=self.today + datetime.timedelta(days=5),
            amount_due=Decimal('10000.00')
        )
        RentPayment.objects.create(
            rent_charge=self.charge,
            payment_date=self.today,
            amount=Decimal('10000.00'),
            payment_method=PaymentMethod.UPI,
            recorded_by=self.owner
        )

    def test_reports_index_view_renders_all_reports(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('finance:reports_index'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Monthly Income Report')
        self.assertContains(resp, 'Monthly Expense Report')
        self.assertContains(resp, 'Yearly Income and Expense Report')
        self.assertContains(resp, 'Shop-wise Rental Income Report')
        self.assertContains(resp, 'Tenant-wise Payment History')
        self.assertContains(resp, 'Pending Rent Report')
        self.assertContains(resp, 'Expense Category Report')
        self.assertContains(resp, 'Complete Transaction Statement')
        self.assertContains(resp, 'Security Deposit Outstanding Report')

    def test_report_html_view(self):
        self.client.force_login(self.owner)
        for report_slug in [
            'monthly_income',
            'monthly_expense',
            'yearly_income_expense',
            'shop_rental_income',
            'tenant_payment_history',
            'pending_rent',
            'expense_category',
            'transaction_statement',
            'security_deposit'
        ]:
            url = reverse('finance:financial_report', kwargs={'report_type': report_slug})
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed for {report_slug}")
            self.assertContains(resp, 'Export to Excel')
            self.assertContains(resp, 'Export to PDF')

    def test_export_to_excel_valid_file(self):
        """Verify that ?export=excel returns a valid, non-empty, openpyxl-readable .xlsx file."""
        self.client.force_login(self.owner)
        url = reverse('finance:financial_report', kwargs={'report_type': 'monthly_income'}) + '?export=excel'
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        self.assertIn('attachment; filename=', resp['Content-Disposition'])
        self.assertTrue(resp.content.startswith(b'PK'))

        # Verify openpyxl can load and parse it
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        self.assertTrue(len(wb.sheetnames) >= 1)
        sheet = wb.active
        self.assertTrue(sheet.max_row >= 2)

    def test_export_to_pdf_valid_file(self):
        """Verify that ?export=pdf returns a valid, non-empty PDF file."""
        self.client.force_login(self.owner)
        url = reverse('finance:financial_report', kwargs={'report_type': 'transaction_statement'}) + '?export=pdf'
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertIn('attachment; filename=', resp['Content-Disposition'])
        # Valid PDF file must start with %PDF-
        self.assertTrue(resp.content.startswith(b'%PDF-'))
