"""
Financial Reporting Engine for Rental CRM.

Implements calculation algorithms for:
1. Monthly Income Report
2. Monthly Expense Report
3. Yearly Income and Expense Report
4. Shop-wise Rental Income Report
5. Tenant-wise Payment History
6. Pending Rent Report
7. Expense Category Report
8. Complete Transaction Statement
9. Security Deposit Outstanding Report

Invariants:
- All financial numbers use DecimalField / Decimal arithmetic.
- Rent due is strictly an obligation receivable and never counted as received income.
- Only actual non-void money movements received are counted as income.
- Security deposits are tracked as liabilities, not operating revenue.
"""
import calendar
import datetime
from decimal import Decimal

from django.db import models
from django.utils import timezone

from apps.finance.models import (
    LIABILITY_CATEGORIES,
    FinancialTransaction,
    OpeningBalance,
    TransactionCategory,
    TransactionType,
)
from apps.rentals.models import (
    PaymentStatus,
    RentCharge,
    RentPayment,
    Shop,
    Tenant,
)


def _parse_date(date_val):
    if not date_val:
        return None
    if isinstance(date_val, (datetime.date, datetime.datetime)):
        return date_val if isinstance(date_val, datetime.date) else date_val.date()
    if isinstance(date_val, str) and date_val.strip():
        try:
            return datetime.date.fromisoformat(date_val.strip())
        except ValueError:
            return None
    return None


# =========================================================================
# 1. Monthly Income Report
# =========================================================================
def get_monthly_income_report(date_from=None, date_to=None, shop_id=None):
    """
    Monthly breakdown of actual received income (rental income, other business income,
    miscellaneous income, less any refunds).
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    qs = FinancialTransaction.objects.filter(
        is_void=False,
        transaction_type=TransactionType.INCOME
    ).select_related('shop', 'created_by').order_by('transaction_date', 'created_at')

    if date_from:
        qs = qs.filter(transaction_date__gte=date_from)
    if date_to:
        qs = qs.filter(transaction_date__lte=date_to)
    if shop_id:
        qs = qs.filter(shop_id=shop_id)

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    items = []
    total_income = Decimal('0.00')
    category_totals = {}

    for txn in qs:
        amount = txn.amount
        total_income += amount
        cat_display = txn.get_category_display()
        category_totals[cat_display] = category_totals.get(cat_display, Decimal('0.00')) + amount

        items.append({
            'id': txn.pk,
            'date': txn.transaction_date,
            'shop_name': txn.shop.name_or_number if txn.shop else '—',
            'shop_id': txn.shop_id,
            'category': txn.category,
            'category_display': cat_display,
            'description': txn.description or txn.source_reference or cat_display,
            'payment_method': txn.get_payment_method_display(),
            'reference_number': txn.reference_number or '—',
            'amount': amount,
        })

    return {
        'title': 'Monthly Income Report',
        'report_type': 'monthly_income',
        'date_from': date_from,
        'date_to': date_to,
        'shop': shop_obj,
        'items': items,
        'category_totals': category_totals,
        'total_income': total_income,
        'count': len(items),
    }


# =========================================================================
# 2. Monthly Expense Report
# =========================================================================
def get_monthly_expense_report(date_from=None, date_to=None, shop_id=None):
    """
    Monthly breakdown of actual expenses paid out (shop repairs, electricity,
    plumbing, maintenance, property taxes, etc.).
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    qs = FinancialTransaction.objects.filter(
        is_void=False,
        transaction_type=TransactionType.EXPENSE
    ).select_related('shop', 'created_by').order_by('transaction_date', 'created_at')

    if date_from:
        qs = qs.filter(transaction_date__gte=date_from)
    if date_to:
        qs = qs.filter(transaction_date__lte=date_to)
    if shop_id:
        qs = qs.filter(shop_id=shop_id)

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    items = []
    total_expenses = Decimal('0.00')
    category_totals = {}

    for txn in qs:
        amount = txn.amount
        total_expenses += amount
        cat_display = txn.get_category_display()
        category_totals[cat_display] = category_totals.get(cat_display, Decimal('0.00')) + amount

        items.append({
            'id': txn.pk,
            'date': txn.transaction_date,
            'shop_name': txn.shop.name_or_number if txn.shop else 'General Property',
            'shop_id': txn.shop_id,
            'category': txn.category,
            'category_display': cat_display,
            'description': txn.description or txn.source_reference or cat_display,
            'payment_method': txn.get_payment_method_display(),
            'reference_number': txn.reference_number or '—',
            'amount': amount,
        })

    return {
        'title': 'Monthly Expense Report',
        'report_type': 'monthly_expense',
        'date_from': date_from,
        'date_to': date_to,
        'shop': shop_obj,
        'items': items,
        'category_totals': category_totals,
        'total_expenses': total_expenses,
        'count': len(items),
    }


# =========================================================================
# 3. Yearly Income and Expense Report
# =========================================================================
def get_yearly_income_expense_report(year=None, shop_id=None):
    """
    Annual 12-month summary comparing actual income received, actual expenses paid,
    net operating margin, and liability movements.
    """
    if not year:
        year = timezone.localdate().year
    else:
        try:
            year = int(year)
        except (ValueError, TypeError):
            year = timezone.localdate().year

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    months = []
    total_income = Decimal('0.00')
    total_expenses = Decimal('0.00')

    for m in range(1, 13):
        m_start = datetime.date(year, m, 1)
        _, m_last_day = calendar.monthrange(year, m)
        m_end = datetime.date(year, m, m_last_day)

        m_inc_qs = FinancialTransaction.objects.filter(
            is_void=False,
            transaction_type=TransactionType.INCOME,
            transaction_date__gte=m_start,
            transaction_date__lte=m_end
        )
        m_exp_qs = FinancialTransaction.objects.filter(
            is_void=False,
            transaction_type=TransactionType.EXPENSE,
            transaction_date__gte=m_start,
            transaction_date__lte=m_end
        )

        if shop_id:
            m_inc_qs = m_inc_qs.filter(shop_id=shop_id)
            m_exp_qs = m_exp_qs.filter(shop_id=shop_id)

        m_inc = m_inc_qs.aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')
        m_exp = m_exp_qs.aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')
        m_net = m_inc - m_exp

        total_income += m_inc
        total_expenses += m_exp

        months.append({
            'month_number': m,
            'month_name': calendar.month_name[m],
            'month_short': calendar.month_abbr[m],
            'income': m_inc,
            'expenses': m_exp,
            'net_margin': m_net,
        })

    net_operating_income = total_income - total_expenses

    return {
        'title': f'Yearly Income and Expense Report ({year})',
        'report_type': 'yearly_income_expense',
        'year': year,
        'shop': shop_obj,
        'months': months,
        'total_income': total_income,
        'total_expenses': total_expenses,
        'net_operating_income': net_operating_income,
    }


# =========================================================================
# 4. Shop-wise Rental Income Report
# =========================================================================
def get_shop_rental_income_report(date_from=None, date_to=None, shop_id=None):
    """
    Rental performance by shop: asking rent, total billed obligations,
    actual rent collected, pending balance, and collection efficiency %.
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    shops_qs = Shop.objects.all().order_by('name_or_number')
    if shop_id:
        shops_qs = shops_qs.filter(pk=shop_id)

    shop_rows = []
    grand_total_billed = Decimal('0.00')
    grand_total_collected = Decimal('0.00')
    grand_total_pending = Decimal('0.00')

    for s in shops_qs:
        charges_qs = RentCharge.objects.filter(lease__shop=s)
        payments_qs = RentPayment.objects.filter(rent_charge__lease__shop=s, is_void=False)

        if date_from:
            charges_qs = charges_qs.filter(billing_month__gte=date_from)
            payments_qs = payments_qs.filter(payment_date__gte=date_from)
        if date_to:
            charges_qs = charges_qs.filter(billing_month__lte=date_to)
            payments_qs = payments_qs.filter(payment_date__lte=date_to)

        billed = charges_qs.aggregate(t=models.Sum('amount_due'))['t'] or Decimal('0.00')
        collected = payments_qs.aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')
        pending = max(Decimal('0.00'), billed - collected)

        efficiency = round(float(collected / billed * 100), 1) if billed > Decimal('0.00') else 0.0

        current_lease = s.active_lease
        tenant_name = current_lease.tenant.full_name if current_lease else '—'

        grand_total_billed += billed
        grand_total_collected += collected
        grand_total_pending += pending

        shop_rows.append({
            'shop_id': s.pk,
            'shop_name': s.name_or_number,
            'tenant_name': tenant_name,
            'rental_status': s.get_rental_status_display(),
            'monthly_rent': s.monthly_rent,
            'total_billed': billed,
            'total_collected': collected,
            'pending_rent': pending,
            'collection_rate': efficiency,
        })

    overall_eff = (
        round(float(grand_total_collected / grand_total_billed * 100), 1)
        if grand_total_billed > Decimal('0.00') else 0.0
    )

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    return {
        'title': 'Shop-wise Rental Income Report',
        'report_type': 'shop_rental_income',
        'date_from': date_from,
        'date_to': date_to,
        'shop': shop_obj,
        'shops': shop_rows,
        'grand_total_billed': grand_total_billed,
        'grand_total_collected': grand_total_collected,
        'grand_total_pending': grand_total_pending,
        'overall_collection_rate': overall_eff,
    }


# =========================================================================
# 5. Tenant-wise Payment History
# =========================================================================
def get_tenant_payment_history_report(tenant_id=None, shop_id=None, date_from=None, date_to=None):
    """
    Itemized payment history per tenant: dates, amounts, billing periods,
    payment channels, and reference IDs.
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    qs = RentPayment.objects.filter(is_void=False).select_related(
        'rent_charge__lease__tenant',
        'rent_charge__lease__shop',
        'recorded_by'
    ).order_by('-payment_date', '-created_at')

    if tenant_id:
        qs = qs.filter(rent_charge__lease__tenant_id=tenant_id)
    if shop_id:
        qs = qs.filter(rent_charge__lease__shop_id=shop_id)
    if date_from:
        qs = qs.filter(payment_date__gte=date_from)
    if date_to:
        qs = qs.filter(payment_date__lte=date_to)

    tenant_obj = Tenant.objects.filter(pk=tenant_id).first() if tenant_id else None
    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    payments = []
    total_paid = Decimal('0.00')

    for p in qs:
        amt = p.amount
        total_paid += amt
        charge = p.rent_charge
        lease = charge.lease
        payments.append({
            'id': p.pk,
            'payment_date': p.payment_date,
            'tenant_name': lease.tenant.full_name,
            'tenant_phone': lease.tenant.phone,
            'shop_name': lease.shop.name_or_number,
            'billing_month': charge.billing_month.strftime('%b %Y'),
            'payment_method': p.get_payment_method_display(),
            'reference_number': p.reference_number or '—',
            'amount': amt,
            'recorded_by': p.recorded_by.username if p.recorded_by else '—',
            'notes': p.notes or '—',
        })

    return {
        'title': 'Tenant-wise Payment History',
        'report_type': 'tenant_payment_history',
        'tenant': tenant_obj,
        'shop': shop_obj,
        'date_from': date_from,
        'date_to': date_to,
        'payments': payments,
        'total_paid': total_paid,
        'count': len(payments),
    }


# =========================================================================
# 6. Pending Rent Report
# =========================================================================
def get_pending_rent_report(shop_id=None, status_filter=None, date_from=None, date_to=None):
    """
    Outstanding rent obligations list: overdue charges, partially paid charges,
    aging days, and overdue contact information.
    """
    today = timezone.localdate()
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    qs = RentCharge.objects.exclude(
        status=PaymentStatus.PAID
    ).select_related(
        'lease__shop', 'lease__tenant'
    ).order_by('due_date')

    if shop_id:
        qs = qs.filter(lease__shop_id=shop_id)
    if status_filter:
        qs = qs.filter(status=status_filter)
    if date_from:
        qs = qs.filter(due_date__gte=date_from)
    if date_to:
        qs = qs.filter(due_date__lte=date_to)

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    charges = []
    total_amount_due = Decimal('0.00')
    total_amount_paid = Decimal('0.00')
    total_pending_amount = Decimal('0.00')

    for c in qs:
        pending = c.pending_amount
        if pending <= Decimal('0.00'):
            continue

        days_overdue = (today - c.due_date).days if (c.due_date and today > c.due_date) else 0

        total_amount_due += c.amount_due
        total_amount_paid += c.amount_paid
        total_pending_amount += pending

        charges.append({
            'id': c.pk,
            'shop_name': c.lease.shop.name_or_number,
            'tenant_name': c.lease.tenant.full_name,
            'tenant_phone': c.lease.tenant.phone,
            'billing_month': c.billing_month.strftime('%b %Y'),
            'due_date': c.due_date,
            'days_overdue': days_overdue,
            'amount_due': c.amount_due,
            'amount_paid': c.amount_paid,
            'pending_amount': pending,
            'status': c.status,
            'status_display': c.get_status_display(),
        })

    return {
        'title': 'Pending Rent Report',
        'report_type': 'pending_rent',
        'shop': shop_obj,
        'status_filter': status_filter,
        'date_from': date_from,
        'date_to': date_to,
        'charges': charges,
        'total_amount_due': total_amount_due,
        'total_amount_paid': total_amount_paid,
        'total_pending_amount': total_pending_amount,
        'count': len(charges),
    }


# =========================================================================
# 7. Expense Category Report
# =========================================================================
def get_expense_category_report(date_from=None, date_to=None, shop_id=None):
    """
    Expense breakdown aggregated by category (shop repairs, electricity,
    plumbing, maintenance, property taxes, misc) with percentages and subtotals.
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    qs = FinancialTransaction.objects.filter(
        is_void=False,
        transaction_type=TransactionType.EXPENSE
    ).select_related('shop', 'created_by').order_by('category', 'transaction_date')

    if date_from:
        qs = qs.filter(transaction_date__gte=date_from)
    if date_to:
        qs = qs.filter(transaction_date__lte=date_to)
    if shop_id:
        qs = qs.filter(shop_id=shop_id)

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    # Calculate grand total first
    total_expenses = qs.aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')

    # Group by category
    cat_map = {}
    items = []
    for txn in qs:
        c = txn.category
        if c not in cat_map:
            cat_map[c] = {
                'category': c,
                'category_display': txn.get_category_display(),
                'count': 0,
                'total_amount': Decimal('0.00'),
                'percentage': 0.0,
            }
        cat_map[c]['count'] += 1
        cat_map[c]['total_amount'] += txn.amount

        items.append({
            'id': txn.pk,
            'date': txn.transaction_date,
            'shop_name': txn.shop.name_or_number if txn.shop else 'General Property',
            'category': c,
            'category_display': txn.get_category_display(),
            'description': txn.description or txn.source_reference or txn.get_category_display(),
            'payment_method': txn.get_payment_method_display(),
            'amount': txn.amount,
        })

    categories_list = []
    for cat_data in cat_map.values():
        if total_expenses > Decimal('0.00'):
            pct = round(float(cat_data['total_amount'] / total_expenses * 100), 1)
        else:
            pct = 0.0
        cat_data['percentage'] = pct
        categories_list.append(cat_data)

    categories_list.sort(key=lambda x: x['total_amount'], reverse=True)

    return {
        'title': 'Expense Category Report',
        'report_type': 'expense_category',
        'date_from': date_from,
        'date_to': date_to,
        'shop': shop_obj,
        'categories': categories_list,
        'items': items,
        'total_expenses': total_expenses,
        'count': len(items),
    }


# =========================================================================
# 8. Complete Transaction Statement
# =========================================================================
def get_transaction_statement_report(date_from=None, date_to=None, shop_id=None, transaction_type=None):
    """
    Chronological General Ledger account statement showing every inflow and outflow,
    source references, transaction types, and running available balance starting from Opening Balance.
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    # 1. Base opening balance
    overall_opening = OpeningBalance.get_current()
    base_opening = overall_opening.amount if overall_opening else Decimal('0.00')

    # If date_from is set, calculate the pre-period balance up to date_from
    prior_inflow = Decimal('0.00')
    prior_outflow = Decimal('0.00')
    if date_from:
        prior_qs = FinancialTransaction.objects.filter(is_void=False, transaction_date__lt=date_from)
        if shop_id:
            prior_qs = prior_qs.filter(shop_id=shop_id)
        prior_inc = prior_qs.filter(transaction_type=TransactionType.INCOME).aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')
        prior_exp = prior_qs.filter(transaction_type=TransactionType.EXPENSE).aggregate(t=models.Sum('amount'))['t'] or Decimal('0.00')
        opening_balance = base_opening + prior_inc - prior_exp
    else:
        opening_balance = base_opening

    # 2. In-period transactions
    qs = FinancialTransaction.objects.filter(is_void=False).select_related(
        'shop', 'created_by'
    ).order_by('transaction_date', 'created_at')

    if date_from:
        qs = qs.filter(transaction_date__gte=date_from)
    if date_to:
        qs = qs.filter(transaction_date__lte=date_to)
    if shop_id:
        qs = qs.filter(shop_id=shop_id)
    if transaction_type:
        qs = qs.filter(transaction_type=transaction_type)

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    statement_rows = []
    running_balance = opening_balance
    total_inflow = Decimal('0.00')
    total_outflow = Decimal('0.00')

    for txn in qs:
        inflow = txn.amount if txn.transaction_type == TransactionType.INCOME else Decimal('0.00')
        outflow = txn.amount if txn.transaction_type == TransactionType.EXPENSE else Decimal('0.00')
        liability = txn.amount if txn.transaction_type == TransactionType.LIABILITY else Decimal('0.00')

        total_inflow += inflow
        total_outflow += outflow

        # Operating available balance adjusts only on actual income and actual expense
        running_balance = running_balance + inflow - outflow

        statement_rows.append({
            'id': txn.pk,
            'date': txn.transaction_date,
            'reference': txn.reference_number or txn.source_reference or f'TXN-{txn.pk}',
            'description': txn.description or txn.get_category_display(),
            'type': txn.transaction_type,
            'type_display': txn.get_transaction_type_display(),
            'category_display': txn.get_category_display(),
            'shop_name': txn.shop.name_or_number if txn.shop else '—',
            'payment_method': txn.get_payment_method_display(),
            'inflow': inflow,
            'outflow': outflow,
            'liability': liability,
            'running_balance': running_balance,
        })

    closing_balance = running_balance

    return {
        'title': 'Complete Transaction Statement',
        'report_type': 'transaction_statement',
        'date_from': date_from,
        'date_to': date_to,
        'shop': shop_obj,
        'transaction_type': transaction_type,
        'statement_rows': statement_rows,
        'opening_balance': opening_balance,
        'closing_balance': closing_balance,
        'total_inflow': total_inflow,
        'total_outflow': total_outflow,
        'count': len(statement_rows),
    }


# =========================================================================
# 9. Security Deposit Outstanding Report
# =========================================================================
def get_security_deposit_report(shop_id=None, date_from=None, date_to=None):
    """
    Outstanding security deposit liabilities held.
    Categorizes deposits received vs. refunded per shop and tenant,
    affirming that refundable security deposits are liabilities and NOT revenue.
    """
    date_from = _parse_date(date_from)
    date_to = _parse_date(date_to)

    qs = FinancialTransaction.objects.filter(
        is_void=False,
        category__in=LIABILITY_CATEGORIES
    ).select_related('shop', 'created_by').order_by('transaction_date')

    if shop_id:
        qs = qs.filter(shop_id=shop_id)
    if date_from:
        qs = qs.filter(transaction_date__gte=date_from)
    if date_to:
        qs = qs.filter(transaction_date__lte=date_to)

    shop_obj = Shop.objects.filter(pk=shop_id).first() if shop_id else None

    # Group by shop / lease
    deposit_map = {}
    for txn in qs:
        s_id = txn.shop_id or 0
        s_name = txn.shop.name_or_number if txn.shop else 'Unallocated Shop'
        current_lease = txn.shop.active_lease if txn.shop else None
        tenant_name = current_lease.tenant.full_name if current_lease else '—'

        if s_id not in deposit_map:
            deposit_map[s_id] = {
                'shop_id': s_id,
                'shop_name': s_name,
                'tenant_name': tenant_name,
                'deposit_received': Decimal('0.00'),
                'deposit_refunded': Decimal('0.00'),
                'net_held': Decimal('0.00'),
                'last_transaction_date': txn.transaction_date,
            }

        if txn.category == TransactionCategory.SECURITY_DEPOSIT:
            deposit_map[s_id]['deposit_received'] += txn.amount
        elif txn.category == TransactionCategory.SECURITY_DEPOSIT_REFUND:
            deposit_map[s_id]['deposit_refunded'] += txn.amount

        deposit_map[s_id]['last_transaction_date'] = txn.transaction_date

    deposit_rows = []
    total_received = Decimal('0.00')
    total_refunded = Decimal('0.00')
    total_liability_held = Decimal('0.00')

    for d in deposit_map.values():
        net = max(Decimal('0.00'), d['deposit_received'] - d['deposit_refunded'])
        d['net_held'] = net
        total_received += d['deposit_received']
        total_refunded += d['deposit_refunded']
        total_liability_held += net
        deposit_rows.append(d)

    deposit_rows.sort(key=lambda x: x['shop_name'])

    return {
        'title': 'Security Deposit Outstanding Report',
        'report_type': 'security_deposit',
        'date_from': date_from,
        'date_to': date_to,
        'shop': shop_obj,
        'deposits': deposit_rows,
        'total_received': total_received,
        'total_refunded': total_refunded,
        'total_liability_held': total_liability_held,
        'count': len(deposit_rows),
    }
