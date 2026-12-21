"""
Forms for Income, Security Deposit Liability, and Expense Management.
"""
import uuid
from decimal import Decimal

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin
from apps.rentals.models import Shop

from .models import (
    EXPENSE_CATEGORY_CHOICES,
    MANUAL_INFLOW_CATEGORY_CHOICES,
    FinancialTransaction,
    OpeningBalance,
    TransactionCategory,
    TransactionType,
    get_expected_transaction_type,
)

MAX_RECEIPT_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


class BaseTransactionForm(BootstrapFormMixin, forms.ModelForm):
    """Shared base form for recording manual financial transactions with idempotency protection."""

    idempotency_key = forms.CharField(
        widget=forms.HiddenInput(),
        required=False,
        max_length=64
    )

    class Meta:
        model = FinancialTransaction
        fields = [
            'category',
            'amount',
            'transaction_date',
            'shop',
            'payment_method',
            'reference_number',
            'source_reference',
            'description',
            'receipt',
            'idempotency_key',
        ]
        widgets = {
            'transaction_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.initial.get('transaction_date') and not (self.instance and self.instance.pk):
            self.initial['transaction_date'] = timezone.localdate()
        if not self.initial.get('idempotency_key') and not (self.instance and self.instance.pk):
            self.initial['idempotency_key'] = str(uuid.uuid4())

        self.fields['shop'].queryset = Shop.objects.all().order_by('name_or_number')
        self.fields['shop'].required = False
        self.fields['shop'].empty_label = _('— General / Not shop-specific —')

        self.fields['amount'].widget.attrs.update({
            'placeholder': _('0.00'),
            'step': '0.01',
            'min': '0.01',
        })
        self.fields['reference_number'].widget.attrs.update({
            'placeholder': _('Optional UPI ID, cheque no., invoice no.')
        })
        self.fields['source_reference'].widget.attrs.update({
            'placeholder': _('Optional source ref (e.g. Agreement #101, Bill #88)')
        })
        self.fields['description'].widget.attrs.update({
            'placeholder': _('Enter details about this transaction...')
        })
        self.fields['receipt'].widget.attrs.update({
            'accept': '.pdf,.jpg,.jpeg,.png,.webp'
        })

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is not None and amount <= Decimal('0.00'):
            raise forms.ValidationError(_('Amount must be greater than zero.'))
        return amount

    def clean_receipt(self):
        receipt = self.cleaned_data.get('receipt')
        if receipt and hasattr(receipt, 'size') and receipt.size > MAX_RECEIPT_SIZE_BYTES:
            raise forms.ValidationError(_('Receipt attachment must be smaller than 5 MB.'))
        return receipt

    def clean_idempotency_key(self):
        key = (self.cleaned_data.get('idempotency_key') or '').strip()
        if not key:
            return None
        if FinancialTransaction.objects.filter(idempotency_key=key).exists():
            raise forms.ValidationError(
                _('This transaction was already submitted. Duplicate entry was prevented.')
            )
        return key


class IncomeTransactionForm(BaseTransactionForm):
    """
    Form for recording non-rent income and refundable security deposits.
    Excludes RENTAL_INCOME so rent payments are only recorded via Rent Management.
    """

    category = forms.ChoiceField(
        label=_('Income / Deposit Category'),
        choices=MANUAL_INFLOW_CATEGORY_CHOICES
    )

    def clean_category(self):
        category = self.cleaned_data.get('category')
        if category == TransactionCategory.RENTAL_INCOME:
            raise forms.ValidationError(
                _('Rental income must be recorded via Rent Management so rent payments are never recorded twice.')
            )
        allowed = {choice[0] for choice in MANUAL_INFLOW_CATEGORY_CHOICES}
        if category not in allowed:
            raise forms.ValidationError(_('Invalid income or deposit category selected.'))
        return category

    def _post_clean(self):
        # Assign canonical transaction_type before Model.full_clean() runs
        category = self.cleaned_data.get('category')
        if category:
            self.instance.transaction_type = get_expected_transaction_type(category)
        super()._post_clean()


class ExpenseTransactionForm(BaseTransactionForm):
    """Form for recording business and property expenses."""

    category = forms.ChoiceField(
        label=_('Expense Category'),
        choices=EXPENSE_CATEGORY_CHOICES
    )

    def clean_category(self):
        category = self.cleaned_data.get('category')
        allowed = {choice[0] for choice in EXPENSE_CATEGORY_CHOICES}
        if category not in allowed:
            raise forms.ValidationError(_('Invalid expense category selected.'))
        return category

    def _post_clean(self):
        self.instance.transaction_type = TransactionType.EXPENSE
        super()._post_clean()


class VoidTransactionForm(BootstrapFormMixin, forms.Form):
    """Form requiring an audit reason before soft-voiding a posted transaction."""

    void_reason = forms.CharField(
        label=_('Reason for Voiding'),
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': _('Explain why this transaction is being voided (e.g., wrong amount, cancelled payment, entered under wrong shop)...')
        }),
        required=True,
        help_text=_('Posted financial transactions are never permanently deleted. Voiding reverses its balance impact while retaining the audit trail.')
    )


class OpeningBalanceForm(BootstrapFormMixin, forms.ModelForm):
    """Form to record or update the ledger's starting opening balance."""

    class Meta:
        model = OpeningBalance
        fields = ['amount', 'as_of_date', 'notes']
        widgets = {
            'as_of_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.initial.get('as_of_date') and not (self.instance and self.instance.pk):
            self.initial['as_of_date'] = timezone.localdate()
        self.fields['amount'].widget.attrs.update({
            'placeholder': _('0.00'),
            'step': '0.01',
            'min': '0.00',
        })
        self.fields['notes'].widget.attrs.update({
            'placeholder': _('e.g. Audited bank balance upon setup')
        })

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is not None and amount < Decimal('0.00'):
            raise forms.ValidationError(_('Opening balance cannot be negative.'))
        return amount

