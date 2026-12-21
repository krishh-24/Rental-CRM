"""
Financial services for General Ledger synchronization and exact Decimal balance calculations.
"""
from decimal import Decimal

from django.db import models, transaction
from django.utils import timezone

from apps.finance.models import (
    FinancialTransaction,
    OpeningBalance,
    TransactionCategory,
    TransactionType,
)


def set_opening_balance(amount, as_of_date=None, notes='', user=None):
    """
    Safely record or update the ledger's opening balance under an atomic transaction.
    """
    with transaction.atomic():
        as_of_date = as_of_date or timezone.localdate()
        ob = OpeningBalance.objects.create(
            amount=amount,
            as_of_date=as_of_date,
            notes=notes,
            created_by=user
        )
        return ob


def sync_rent_payment_to_ledger(rent_payment):
    """
    Atomically create or synchronize the 1:1 FinancialTransaction for a RentPayment.

    Guarantees:
    - A RentPayment is NEVER recorded twice in the general ledger.
    - Uses select_for_update() to prevent race conditions during concurrent updates.
    - Sets source_reference = 'RentPayment #<id>'.
    - Voiding a RentPayment atomically marks its ledger entry as void.
    """
    with transaction.atomic():
        charge = rent_payment.rent_charge
        lease = charge.lease
        shop = lease.shop
        month_label = charge.billing_month.strftime('%B %Y') if charge.billing_month else ''

        desc_parts = [
            f"Rent payment for {shop.name_or_number} ({month_label}) - {lease.tenant.full_name}"
        ]
        if rent_payment.notes:
            desc_parts.append(rent_payment.notes)
        description = ' | '.join(desc_parts)
        source_ref = f"RentPayment #{rent_payment.pk}"

        existing = FinancialTransaction.objects.select_for_update().filter(rent_payment=rent_payment).first()
        if existing is None:
            tx = FinancialTransaction.objects.create(
                transaction_type=TransactionType.INCOME,
                category=TransactionCategory.RENTAL_INCOME,
                amount=rent_payment.amount,
                transaction_date=rent_payment.payment_date,
                shop=shop,
                lease=lease,
                rent_payment=rent_payment,
                payment_method=rent_payment.payment_method,
                reference_number=rent_payment.reference_number,
                source_reference=source_ref,
                description=description,
                created_by=rent_payment.recorded_by,
                is_void=rent_payment.is_void,
                void_reason=rent_payment.void_reason,
                voided_at=rent_payment.voided_at,
                voided_by=rent_payment.voided_by,
            )
            return tx

        # Update existing ledger entry cleanly without creating duplicates or recursion
        FinancialTransaction.objects.filter(pk=existing.pk).update(
            amount=rent_payment.amount,
            transaction_date=rent_payment.payment_date,
            shop=shop,
            lease=lease,
            payment_method=rent_payment.payment_method,
            reference_number=rent_payment.reference_number,
            source_reference=source_ref,
            description=description,
            is_void=rent_payment.is_void,
            void_reason=rent_payment.void_reason,
            voided_at=rent_payment.voided_at,
            voided_by=rent_payment.voided_by,
            updated_at=timezone.now(),
        )
        existing.refresh_from_db()
        return existing


def get_financial_summary(queryset=None, start_date=None, end_date=None, shop=None):
    """
    Calculate exact Decimal financial summaries across active (non-void) transactions.

    Formula:
    Available Balance = Opening Balance + Actual Income Received - Actual Expenses Paid.

    Rules:
    - Opening balance tracked separately.
    - Rent charges are NOT counted as received income (only money actually received via RentPayment counts).
    - Refundable security deposits are tracked as liabilities, NOT operating revenue.
    - Income refunds offset actual income received.
    - Expense refunds offset actual expenses paid.
    - Security deposit refunds offset security deposit liabilities.
    """
    qs = queryset if queryset is not None else FinancialTransaction.objects.all()
    qs = qs.filter(is_void=False)

    if start_date:
        qs = qs.filter(transaction_date__gte=start_date)
    if end_date:
        qs = qs.filter(transaction_date__lte=end_date)
    if shop:
        qs = qs.filter(shop=shop)

    category_totals = {
        row['category']: row['total'] or Decimal('0.00')
        for row in qs.values('category').annotate(total=models.Sum('amount'))
    }

    # Gross Operating Income
    rental_income = category_totals.get(TransactionCategory.RENTAL_INCOME, Decimal('0.00'))
    other_business_income = category_totals.get(TransactionCategory.OTHER_BUSINESS_INCOME, Decimal('0.00'))
    misc_income = category_totals.get(TransactionCategory.MISC_INCOME, Decimal('0.00'))
    income_refunds = category_totals.get(TransactionCategory.INCOME_REFUND, Decimal('0.00'))

    # Net Actual Income Received (Income refunds reverse/offset actual income received)
    gross_income = rental_income + other_business_income + misc_income
    actual_income_received = max(Decimal('0.00'), gross_income - income_refunds)
    other_income = other_business_income + misc_income

    # Gross Operating Expenses
    operating_expense_categories = [
        TransactionCategory.SHOP_REPAIRS,
        TransactionCategory.ELECTRICITY,
        TransactionCategory.PLUMBING,
        TransactionCategory.MAINTENANCE,
        TransactionCategory.PROPERTY_TAXES,
        TransactionCategory.MISC_EXPENSE,
    ]
    gross_expenses = sum(
        (category_totals.get(cat, Decimal('0.00')) for cat in operating_expense_categories),
        Decimal('0.00')
    )
    # Expense refunds reverse/offset actual expenses paid
    expense_refunds = category_totals.get(TransactionCategory.EXPENSE_REFUND, Decimal('0.00'))
    actual_expenses_paid = max(Decimal('0.00'), gross_expenses - expense_refunds)

    # Opening Balance
    opening_balance = OpeningBalance.get_current_amount()

    # Available Balance = Opening Balance + Actual Income Received - Actual Expenses Paid
    available_balance = opening_balance + actual_income_received - actual_expenses_paid

    # Security Deposits (Liabilities)
    security_deposits_received = category_totals.get(TransactionCategory.SECURITY_DEPOSIT, Decimal('0.00'))
    security_deposits_refunded = category_totals.get(TransactionCategory.SECURITY_DEPOSIT_REFUND, Decimal('0.00'))
    security_deposits_liability = security_deposits_received - security_deposits_refunded

    # Total Cash Held = Available Balance + Net Security Deposit Liabilities
    total_cash_balance = available_balance + security_deposits_liability

    expense_breakdown = [
        {
            'code': cat.value,
            'label': cat.label,
            'total': category_totals.get(cat.value, Decimal('0.00')),
        }
        for cat in operating_expense_categories
    ]

    return {
        'opening_balance': opening_balance,
        'rental_income': rental_income,
        'other_business_income': other_business_income,
        'misc_income': misc_income,
        'other_income': other_income,
        'income_refunds': income_refunds,
        'expense_refunds': expense_refunds,
        'actual_income_received': actual_income_received,
        'actual_expenses_paid': actual_expenses_paid,
        'total_revenue': actual_income_received,
        'total_expenses': actual_expenses_paid,
        'available_balance': available_balance,
        'security_deposits_received': security_deposits_received,
        'security_deposits_refunded': security_deposits_refunded,
        'security_deposits_liability': security_deposits_liability,
        'total_cash_balance': total_cash_balance,
        'expense_breakdown': expense_breakdown,
    }


def get_dashboard_analytics(period='this_month', date_from=None, date_to=None):
    """
    Central financial analytics engine for the main Dashboard.
    Fetches actual database figures, computes real-time ledger balances,
    generates Chart.js datasets, and compiles actionable operational sections.
    """
    import calendar
    import datetime

    from apps.rentals.models import (
        PaymentStatus,
        RentalStatus,
        RentCharge,
        Shop,
    )

    today = timezone.localdate()

    # Parse dates if passed as strings
    if isinstance(date_from, str) and date_from.strip():
        try:
            date_from = datetime.date.fromisoformat(date_from.strip())
        except ValueError:
            date_from = None
    if isinstance(date_to, str) and date_to.strip():
        try:
            date_to = datetime.date.fromisoformat(date_to.strip())
        except ValueError:
            date_to = None

    # Compute filter boundary dates
    if period == 'today':
        filter_start = today
        filter_end = today
    elif period == 'this_year':
        filter_start = today.replace(month=1, day=1)
        filter_end = today.replace(month=12, day=31)
    elif period == 'custom' and date_from and date_to:
        filter_start = min(date_from, date_to)
        filter_end = max(date_from, date_to)
    else:
        period = 'this_month'
        filter_start = today.replace(day=1)
        _, last_day = calendar.monthrange(today.year, today.month)
        filter_end = today.replace(day=last_day)

    # 1. Total available balance (ledger-wide)
    overall_summary = get_financial_summary()
    total_available_balance = overall_summary['available_balance']

    # 2 & 3. Income & Expenses for current month
    cur_month_start = today.replace(day=1)
    _, cur_last_day = calendar.monthrange(today.year, today.month)
    cur_month_end = today.replace(day=cur_last_day)
    cur_month_summary = get_financial_summary(start_date=cur_month_start, end_date=cur_month_end)
    total_income_this_month = cur_month_summary['actual_income_received']
    total_expenses_this_month = cur_month_summary['actual_expenses_paid']

    # Filtered range summary
    filtered_summary = get_financial_summary(start_date=filter_start, end_date=filter_end)
    filtered_income = filtered_summary['actual_income_received']
    filtered_expenses = filtered_summary['actual_expenses_paid']

    # 4. Pending rent across all rent charges
    charge_totals = RentCharge.objects.aggregate(
        total_due=models.Sum('amount_due'),
        total_paid=models.Sum('amount_paid')
    )
    total_due = charge_totals['total_due'] or Decimal('0.00')
    total_paid = charge_totals['total_paid'] or Decimal('0.00')
    pending_rent = max(Decimal('0.00'), total_due - total_paid)

    # 5 & 6. Shop occupancy
    total_shops = Shop.objects.count()
    total_occupied_shops = Shop.objects.filter(rental_status=RentalStatus.OCCUPIED).count()
    total_vacant_shops = Shop.objects.filter(rental_status=RentalStatus.VACANT).count()
    occupancy_rate = round((total_occupied_shops / total_shops * 100), 1) if total_shops > 0 else 0.0

    # -------------------------------------------------------------
    # CHARTS DATA
    # -------------------------------------------------------------
    # Chart 1: Monthly Income vs Expenses (Last 6 months)
    # Chart 4: Monthly Financial Balance Trend (Last 6 months cumulative)
    month_labels = []
    month_incomes = []
    month_expenses = []
    month_balances = []

    for i in range(5, -1, -1):
        # Calculate year and month for (today - i months)
        y = today.year
        m = today.month - i
        while m <= 0:
            m += 12
            y -= 1
        m_start = datetime.date(y, m, 1)
        _, m_last = calendar.monthrange(y, m)
        m_end = datetime.date(y, m, m_last)

        m_summary = get_financial_summary(start_date=m_start, end_date=m_end)
        cumul_summary = get_financial_summary(end_date=m_end)

        label = m_start.strftime('%b %Y')
        month_labels.append(label)
        month_incomes.append(float(m_summary['actual_income_received']))
        month_expenses.append(float(m_summary['actual_expenses_paid']))
        month_balances.append(float(cumul_summary['available_balance']))

    chart_monthly_income_expense = {
        'labels': month_labels,
        'income': month_incomes,
        'expenses': month_expenses,
    }

    chart_balance_trend = {
        'labels': month_labels,
        'data': month_balances,
    }

    # Chart 2: Income Distribution by Shop (Filtered range)
    shop_income_qs = FinancialTransaction.objects.filter(
        is_void=False,
        transaction_type=TransactionType.INCOME,
        transaction_date__gte=filter_start,
        transaction_date__lte=filter_end
    ).values('shop__name_or_number').annotate(total=models.Sum('amount')).order_by('-total')

    shop_labels = []
    shop_data = []
    for row in shop_income_qs:
        name = row['shop__name_or_number'] or 'General / Non-Shop'
        shop_labels.append(name)
        shop_data.append(float(row['total'] or 0))

    if not shop_labels:
        # Fallback to all shops if no income in range
        for shop in Shop.objects.all()[:5]:
            shop_labels.append(shop.name_or_number)
            shop_data.append(0.0)
        if not shop_labels:
            shop_labels = ['No Income Yet']
            shop_data = [0.0]

    chart_income_by_shop = {
        'labels': shop_labels,
        'data': shop_data,
    }

    # Chart 3: Expense Distribution by Category (Filtered range)
    exp_labels = []
    exp_data = []
    for item in filtered_summary['expense_breakdown']:
        exp_labels.append(item['label'])
        exp_data.append(float(item['total']))

    chart_expense_by_category = {
        'labels': exp_labels,
        'data': exp_data,
    }

    # -------------------------------------------------------------
    # ADDITIONAL SECTIONS
    # -------------------------------------------------------------
    recent_transactions = FinancialTransaction.objects.select_related(
        'shop', 'created_by'
    ).order_by('-transaction_date', '-created_at')[:8]

    pending_rent_charges = RentCharge.objects.exclude(
        status=PaymentStatus.PAID
    ).select_related('lease__shop', 'lease__tenant').order_by('due_date')[:8]

    overdue_qs = RentCharge.objects.filter(
        status=PaymentStatus.OVERDUE
    ).select_related('lease__shop', 'lease__tenant').order_by('due_date')
    overdue_charges = []
    for c in overdue_qs:
        c.days_overdue = (today - c.due_date).days if c.due_date else 0
        overdue_charges.append(c)

    shop_occupancy_list = Shop.objects.all().prefetch_related('leases__tenant').order_by('name_or_number')

    upcoming_due_end = today + datetime.timedelta(days=30)
    upcoming_rent_charges = RentCharge.objects.filter(
        due_date__gte=today,
        due_date__lte=upcoming_due_end
    ).exclude(status=PaymentStatus.PAID).select_related('lease__shop', 'lease__tenant').order_by('due_date')[:8]

    return {
        # Active filter parameters
        'period': period,
        'filter_start': filter_start,
        'filter_end': filter_end,
        'date_from': date_from,
        'date_to': date_to,

        # 6 Main Summary Cards
        'total_available_balance': total_available_balance,
        'total_income_this_month': total_income_this_month,
        'total_expenses_this_month': total_expenses_this_month,
        'filtered_income': filtered_income,
        'filtered_expenses': filtered_expenses,
        'pending_rent': pending_rent,
        'total_occupied_shops': total_occupied_shops,
        'total_vacant_shops': total_vacant_shops,
        'total_shops': total_shops,
        'occupancy_rate': occupancy_rate,

        # 4 Chart Datasets
        'chart_monthly_income_expense': chart_monthly_income_expense,
        'chart_income_by_shop': chart_income_by_shop,
        'chart_expense_by_category': chart_expense_by_category,
        'chart_balance_trend': chart_balance_trend,

        # Operational Sections
        'recent_transactions': recent_transactions,
        'pending_rent_charges': pending_rent_charges,
        'overdue_charges': overdue_charges,
        'shop_occupancy_list': shop_occupancy_list,
        'upcoming_rent_charges': upcoming_rent_charges,

        # Extra balance details
        'opening_balance': overall_summary['opening_balance'],
        'security_deposits_liability': overall_summary['security_deposits_liability'],
        'total_cash_balance': overall_summary['total_cash_balance'],
    }
