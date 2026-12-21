"""
Views for General Income, Security Deposit Liability, and Expense Management.
"""
import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, DetailView, ListView, View

from apps.core.views import OwnerRequiredMixin
from apps.rentals.models import PaymentMethod, Shop, Tenant

from .exporters import export_report_to_excel, export_report_to_pdf
from .forms import (
    ExpenseTransactionForm,
    IncomeTransactionForm,
    OpeningBalanceForm,
    VoidTransactionForm,
)
from .models import (
    FinancialTransaction,
    OpeningBalance,
    TransactionCategory,
    TransactionType,
)
from .reports import (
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
from .services import get_financial_summary, set_opening_balance


class TransactionListView(LoginRequiredMixin, ListView):
    """Unified General Ledger listing income, expenses, and security deposit liabilities."""
    model = FinancialTransaction
    template_name = 'finance/transaction_list.html'
    context_object_name = 'transactions'
    paginate_by = 25

    def _parse_date(self, param_name):
        val = self.request.GET.get(param_name, '').strip()
        if not val:
            return None
        try:
            return datetime.date.fromisoformat(val)
        except ValueError:
            return None

    def get_queryset(self):
        qs = FinancialTransaction.objects.select_related(
            'shop', 'lease', 'rent_payment__rent_charge', 'created_by', 'voided_by'
        ).all()

        q = self.request.GET.get('q', '').strip()
        tx_type = self.request.GET.get('type', '').strip().lower()
        category = self.request.GET.get('category', '').strip().lower()
        shop_id = self.request.GET.get('shop', '').strip()
        method = self.request.GET.get('method', '').strip().lower()
        void_filter = self.request.GET.get('void', '').strip().lower()
        date_from = self._parse_date('date_from')
        date_to = self._parse_date('date_to')

        if q:
            qs = qs.filter(
                Q(description__icontains=q) |
                Q(reference_number__icontains=q) |
                Q(source_reference__icontains=q) |
                Q(shop__name_or_number__icontains=q)
            )

        if tx_type in [t.value for t in TransactionType]:
            qs = qs.filter(transaction_type=tx_type)

        if category in [c.value for c in TransactionCategory]:
            qs = qs.filter(category=category)

        if shop_id.isdigit():
            qs = qs.filter(shop_id=int(shop_id))

        if method in [m.value for m in PaymentMethod]:
            qs = qs.filter(payment_method=method)

        if void_filter == 'active':
            qs = qs.filter(is_void=False)
        elif void_filter == 'void':
            qs = qs.filter(is_void=True)

        if date_from:
            qs = qs.filter(transaction_date__gte=date_from)
        if date_to:
            qs = qs.filter(transaction_date__lte=date_to)

        return qs.order_by('-transaction_date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        date_from = self._parse_date('date_from')
        date_to = self._parse_date('date_to')
        shop_id = self.request.GET.get('shop', '').strip()
        shop_obj = Shop.objects.filter(pk=int(shop_id)).first() if shop_id.isdigit() else None

        context['summary'] = get_financial_summary(
            start_date=date_from,
            end_date=date_to,
            shop=shop_obj,
        )
        context['shops'] = Shop.objects.all().order_by('name_or_number')
        context['transaction_types'] = TransactionType.choices
        context['categories'] = TransactionCategory.choices
        context['payment_methods'] = PaymentMethod.choices

        context['search_query'] = self.request.GET.get('q', '')
        context['current_type'] = self.request.GET.get('type', '')
        context['current_category'] = self.request.GET.get('category', '')
        context['current_shop'] = shop_id
        context['current_method'] = self.request.GET.get('method', '')
        context['current_void'] = self.request.GET.get('void', '')
        context['date_from'] = self.request.GET.get('date_from', '')
        context['date_to'] = self.request.GET.get('date_to', '')
        context['opening_balance_form'] = OpeningBalanceForm(
            initial={
                'amount': context['summary']['opening_balance'],
                'as_of_date': OpeningBalance.get_current().as_of_date if OpeningBalance.get_current() else None,
                'notes': OpeningBalance.get_current().notes if OpeningBalance.get_current() else '',
            }
        )
        return context


class IncomeCreateView(LoginRequiredMixin, CreateView):
    """Record non-rent income or refundable security deposit transactions."""
    model = FinancialTransaction
    form_class = IncomeTransactionForm
    template_name = 'finance/transaction_form.html'

    def form_valid(self, form):
        try:
            with transaction.atomic():
                tx = form.save(commit=False)
                tx.created_by = self.request.user
                tx.save()
                self.object = tx
        except IntegrityError:
            messages.warning(
                self.request,
                _('Duplicate submission prevented. This transaction was already recorded.')
            )
            return redirect('finance:transaction_list')

        if self.object.transaction_type == TransactionType.LIABILITY:
            messages.success(
                self.request,
                _('{cat} of ₹{amount} recorded under Security Deposit Liabilities.')
                .format(cat=self.object.get_category_display(), amount=self.object.amount)
            )
        else:
            messages.success(
                self.request,
                _('{cat} of ₹{amount} recorded successfully.')
                .format(cat=self.object.get_category_display(), amount=self.object.amount)
            )
        return redirect('finance:transaction_detail', pk=self.object.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_mode'] = 'income'
        context['title'] = _('Record Income / Security Deposit')
        context['subtitle'] = _(
            'Record security deposits (tracked as liabilities), other business income, or miscellaneous income.'
        )
        context['submit_text'] = _('Save Income / Deposit')
        context['submit_btn_class'] = 'btn-success'
        return context


class ExpenseCreateView(LoginRequiredMixin, CreateView):
    """Record business and property expenses."""
    model = FinancialTransaction
    form_class = ExpenseTransactionForm
    template_name = 'finance/transaction_form.html'

    def form_valid(self, form):
        try:
            with transaction.atomic():
                tx = form.save(commit=False)
                tx.transaction_type = TransactionType.EXPENSE
                tx.created_by = self.request.user
                tx.save()
                self.object = tx
        except IntegrityError:
            messages.warning(
                self.request,
                _('Duplicate submission prevented. This expense was already recorded.')
            )
            return redirect('finance:transaction_list')

        messages.success(
            self.request,
            _('Expense ({cat}) of ₹{amount} recorded. Available balance updated.')
            .format(cat=self.object.get_category_display(), amount=self.object.amount)
        )
        return redirect('finance:transaction_detail', pk=self.object.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_mode'] = 'expense'
        context['title'] = _('Record Expense')
        context['subtitle'] = _(
            'Record shop repairs, electricity, plumbing, maintenance, property taxes, or miscellaneous expenses.'
        )
        context['submit_text'] = _('Save Expense')
        context['submit_btn_class'] = 'btn-danger'
        return context


class TransactionDetailView(LoginRequiredMixin, DetailView):
    """Display full transaction details, receipt attachment, and audit trail."""
    model = FinancialTransaction
    template_name = 'finance/transaction_detail.html'
    context_object_name = 'tx'

    def get_queryset(self):
        return FinancialTransaction.objects.select_related(
            'shop', 'lease__tenant', 'rent_payment__rent_charge', 'created_by', 'voided_by'
        )


class TransactionVoidView(LoginRequiredMixin, OwnerRequiredMixin, View):
    """Soft-void a posted financial transaction with a mandatory audit reason (Owner only)."""

    def get(self, request, pk):
        tx = get_object_or_404(FinancialTransaction, pk=pk)
        if tx.is_void:
            messages.warning(request, _('This financial transaction has already been voided.'))
            return redirect('finance:transaction_detail', pk=tx.pk)

        return render(request, 'finance/transaction_void.html', {
            'tx': tx,
            'form': VoidTransactionForm(),
        })

    def post(self, request, pk):
        tx = get_object_or_404(FinancialTransaction, pk=pk)
        if tx.is_void:
            messages.warning(request, _('This financial transaction has already been voided.'))
            return redirect('finance:transaction_detail', pk=tx.pk)

        form = VoidTransactionForm(request.POST)
        if form.is_valid():
            try:
                tx.void(reason=form.cleaned_data['void_reason'], user=request.user)
                messages.info(
                    request,
                    _('Transaction of ₹{amount} ({cat}) has been voided. Balances recalculated.')
                    .format(amount=tx.amount, cat=tx.get_category_display())
                )
                return redirect('finance:transaction_detail', pk=tx.pk)
            except ValidationError as exc:
                form.add_error(None, exc)

        return render(request, 'finance/transaction_void.html', {
            'tx': tx,
            'form': form,
        })


class OpeningBalanceUpdateView(LoginRequiredMixin, OwnerRequiredMixin, View):
    """View and update the ledger's starting opening balance (Owner only)."""

    def get(self, request):
        current_ob = OpeningBalance.get_current()
        initial_data = {}
        if current_ob:
            initial_data = {
                'amount': current_ob.amount,
                'as_of_date': current_ob.as_of_date,
                'notes': current_ob.notes,
            }
        form = OpeningBalanceForm(initial=initial_data)
        return render(request, 'finance/opening_balance_form.html', {
            'form': form,
            'current_ob': current_ob,
        })

    def post(self, request):
        form = OpeningBalanceForm(request.POST)
        if form.is_valid():
            ob = set_opening_balance(
                amount=form.cleaned_data['amount'],
                as_of_date=form.cleaned_data['as_of_date'],
                notes=form.cleaned_data['notes'],
                user=request.user
            )
            messages.success(
                request,
                _('Opening balance of ₹{amount} (as of {date}) updated successfully.')
                .format(amount=ob.amount, date=ob.as_of_date)
            )
            return redirect('finance:transaction_list')

        current_ob = OpeningBalance.get_current()
        return render(request, 'finance/opening_balance_form.html', {
            'form': form,
            'current_ob': current_ob,
        })


class ReportsIndexView(LoginRequiredMixin, View):
    """Hub for all 9 Financial Reports."""

    def get(self, request):
        reports = [
            {
                'slug': 'monthly_income',
                'title': _('Monthly Income Report'),
                'description': _('Detailed breakdown of actual rental income, other business revenues, and net received funds.'),
                'icon': 'bi-graph-up-arrow',
                'badge': _('Income'),
                'badge_color': 'success',
            },
            {
                'slug': 'monthly_expense',
                'title': _('Monthly Expense Report'),
                'description': _('Categorized operational disbursements including repairs, electricity, plumbing, and taxes.'),
                'icon': 'bi-graph-down-arrow',
                'badge': _('Expense'),
                'badge_color': 'danger',
            },
            {
                'slug': 'yearly_income_expense',
                'title': _('Yearly Income and Expense Report'),
                'description': _('Month-by-month annual comparison of revenue vs. operational costs with net margins.'),
                'icon': 'bi-calendar-range',
                'badge': _('Annual'),
                'badge_color': 'primary',
            },
            {
                'slug': 'shop_rental_income',
                'title': _('Shop-wise Rental Income Report'),
                'description': _('Asking rent, total billed obligations, actual money collected, and pending balances per commercial unit.'),
                'icon': 'bi-shop',
                'badge': _('Shops'),
                'badge_color': 'info',
            },
            {
                'slug': 'tenant_payment_history',
                'title': _('Tenant-wise Payment History'),
                'description': _('Complete chronological payment trail per tenant with payment channels, receipts, and dates.'),
                'icon': 'bi-person-check',
                'badge': _('Tenants'),
                'badge_color': 'secondary',
            },
            {
                'slug': 'pending_rent',
                'title': _('Pending Rent Report'),
                'description': _('Outstanding rent obligations, aging days, overdue accounts, and delinquent balances.'),
                'icon': 'bi-hourglass-split',
                'badge': _('Receivables'),
                'badge_color': 'warning text-dark',
            },
            {
                'slug': 'expense_category',
                'title': _('Expense Category Report'),
                'description': _('Disbursement breakdown grouped by category with percentages, counts, and totals.'),
                'icon': 'bi-pie-chart-fill',
                'badge': _('Categories'),
                'badge_color': 'dark',
            },
            {
                'slug': 'transaction_statement',
                'title': _('Complete Transaction Statement'),
                'description': _('Official chronological statement of all ledger inflows, outflows, and running balances.'),
                'icon': 'bi-journal-text',
                'badge': _('Ledger Statement'),
                'badge_color': 'primary',
            },
            {
                'slug': 'security_deposit',
                'title': _('Security Deposit Outstanding Report'),
                'description': _('Held security deposit liabilities per shop and tenant, tracked separately from revenue.'),
                'icon': 'bi-shield-lock',
                'badge': _('Liabilities'),
                'badge_color': 'secondary',
            },
        ]
        return render(request, 'finance/reports/index.html', {'reports': reports})


class FinancialReportView(LoginRequiredMixin, View):
    """
    Unified view for generating, filtering, viewing, and exporting
    each of the 9 financial reports.
    """

    REPORT_DISPATCHER = {
        'monthly_income': get_monthly_income_report,
        'monthly_expense': get_monthly_expense_report,
        'yearly_income_expense': get_yearly_income_expense_report,
        'shop_rental_income': get_shop_rental_income_report,
        'tenant_payment_history': get_tenant_payment_history_report,
        'pending_rent': get_pending_rent_report,
        'expense_category': get_expense_category_report,
        'transaction_statement': get_transaction_statement_report,
        'security_deposit': get_security_deposit_report,
    }

    def get(self, request, report_type):
        fetcher = self.REPORT_DISPATCHER.get(report_type)
        if not fetcher:
            messages.error(request, _('Invalid report requested.'))
            return redirect('finance:reports_index')

        # Read filters from GET
        date_from = request.GET.get('date_from', '').strip()
        date_to = request.GET.get('date_to', '').strip()
        shop_id = request.GET.get('shop_id', '').strip()
        tenant_id = request.GET.get('tenant_id', '').strip()
        status_filter = request.GET.get('status', '').strip()
        transaction_type = request.GET.get('type', '').strip()
        year = request.GET.get('year', '').strip()

        # Build kwargs for fetcher based on report type
        kwargs = {}
        if report_type == 'yearly_income_expense':
            if year:
                kwargs['year'] = year
            if shop_id:
                kwargs['shop_id'] = shop_id
        elif report_type == 'tenant_payment_history':
            if tenant_id:
                kwargs['tenant_id'] = tenant_id
            if shop_id:
                kwargs['shop_id'] = shop_id
            if date_from:
                kwargs['date_from'] = date_from
            if date_to:
                kwargs['date_to'] = date_to
        elif report_type == 'pending_rent':
            if shop_id:
                kwargs['shop_id'] = shop_id
            if status_filter:
                kwargs['status_filter'] = status_filter
            if date_from:
                kwargs['date_from'] = date_from
            if date_to:
                kwargs['date_to'] = date_to
        elif report_type == 'transaction_statement':
            if date_from:
                kwargs['date_from'] = date_from
            if date_to:
                kwargs['date_to'] = date_to
            if shop_id:
                kwargs['shop_id'] = shop_id
            if transaction_type:
                kwargs['transaction_type'] = transaction_type
        else:
            if date_from:
                kwargs['date_from'] = date_from
            if date_to:
                kwargs['date_to'] = date_to
            if shop_id:
                kwargs['shop_id'] = shop_id

        report_data = fetcher(**kwargs)

        # Check export parameter
        export = request.GET.get('export', '').lower().strip()
        if export == 'excel':
            return export_report_to_excel(report_type, report_data)
        elif export == 'pdf':
            return export_report_to_pdf(report_type, report_data)

        # Render HTML report
        context = {
            'report_type': report_type,
            'report_data': report_data,
            'date_from': date_from,
            'date_to': date_to,
            'selected_shop_id': shop_id,
            'selected_tenant_id': tenant_id,
            'selected_status': status_filter,
            'selected_type': transaction_type,
            'selected_year': year,
            'shops': Shop.objects.all().order_by('name_or_number'),
            'tenants': Tenant.objects.filter(is_archived=False).order_by('full_name'),
        }
        return render(request, 'finance/reports/report_detail.html', context)


