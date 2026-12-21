"""
Models for General Income, Expense, and Security Deposit Liability Management.

Financial Invariants:
1. Rent payments are linked 1:1 with RentPayment (never recorded twice).
2. Security deposits are tracked as Liabilities, never as ordinary Revenue.
3. All monetary figures use DecimalField (never float).
4. Multi-record financial updates execute inside transaction.atomic().
5. Accidental duplicate submissions are blocked by unique idempotency_key.
6. Posted financial transactions cannot be permanently deleted (soft-void audit trail only).
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.rentals.models import PaymentMethod


class TransactionType(models.TextChoices):
    """High-level accounting classification for financial transactions."""
    INCOME = 'income', _('Income (Revenue)')
    EXPENSE = 'expense', _('Expense')
    LIABILITY = 'liability', _('Security Deposit (Liability)')


class TransactionCategory(models.TextChoices):
    """Granular categories for income, expenses, and security deposits."""
    # Income (Ordinary Operating Revenue)
    RENTAL_INCOME = 'rental_income', _('Rental Income')
    OTHER_BUSINESS_INCOME = 'other_business_income', _('Other Business Income')
    MISC_INCOME = 'misc_income', _('Miscellaneous Income')
    EXPENSE_REFUND = 'expense_refund', _('Expense Refund / Vendor Credit')

    # Security Deposit Liabilities (Tracked separately from revenue)
    SECURITY_DEPOSIT = 'security_deposit', _('Security Deposit Received')
    SECURITY_DEPOSIT_REFUND = 'security_deposit_refund', _('Security Deposit Refunded')

    # Expenses
    SHOP_REPAIRS = 'shop_repairs', _('Shop Repairs')
    ELECTRICITY = 'electricity', _('Electricity')
    PLUMBING = 'plumbing', _('Plumbing')
    MAINTENANCE = 'maintenance', _('Maintenance')
    PROPERTY_TAXES = 'property_taxes', _('Property Taxes')
    MISC_EXPENSE = 'misc_expense', _('Other Miscellaneous Expense')
    INCOME_REFUND = 'income_refund', _('Rent / Income Refunded')


INCOME_CATEGORIES = {
    TransactionCategory.RENTAL_INCOME,
    TransactionCategory.OTHER_BUSINESS_INCOME,
    TransactionCategory.MISC_INCOME,
    TransactionCategory.EXPENSE_REFUND,
}

LIABILITY_CATEGORIES = {
    TransactionCategory.SECURITY_DEPOSIT,
    TransactionCategory.SECURITY_DEPOSIT_REFUND,
}

EXPENSE_CATEGORIES = {
    TransactionCategory.SHOP_REPAIRS,
    TransactionCategory.ELECTRICITY,
    TransactionCategory.PLUMBING,
    TransactionCategory.MAINTENANCE,
    TransactionCategory.PROPERTY_TAXES,
    TransactionCategory.MISC_EXPENSE,
    TransactionCategory.INCOME_REFUND,
}

# Manual income/inflow categories permitted in the Income form (excludes RENTAL_INCOME)
MANUAL_INFLOW_CATEGORY_CHOICES = [
    (TransactionCategory.SECURITY_DEPOSIT, _('Security Deposit Received (Refundable Liability)')),
    (TransactionCategory.OTHER_BUSINESS_INCOME, _('Other Business Income')),
    (TransactionCategory.MISC_INCOME, _('Additional Miscellaneous Income')),
    (TransactionCategory.EXPENSE_REFUND, _('Expense Refund / Vendor Credit')),
    (TransactionCategory.SECURITY_DEPOSIT_REFUND, _('Security Deposit Refunded (Liability Payout)')),
]

EXPENSE_CATEGORY_CHOICES = [
    (TransactionCategory.SHOP_REPAIRS, _('Shop Repairs')),
    (TransactionCategory.ELECTRICITY, _('Electricity')),
    (TransactionCategory.PLUMBING, _('Plumbing')),
    (TransactionCategory.MAINTENANCE, _('Maintenance')),
    (TransactionCategory.PROPERTY_TAXES, _('Property Taxes')),
    (TransactionCategory.MISC_EXPENSE, _('Other Miscellaneous Expense')),
    (TransactionCategory.INCOME_REFUND, _('Rent / Income Refunded to Tenant')),
]


def get_expected_transaction_type(category):
    """Return the canonical TransactionType for a given TransactionCategory."""
    if category in INCOME_CATEGORIES:
        return TransactionType.INCOME
    if category in LIABILITY_CATEGORIES:
        return TransactionType.LIABILITY
    if category in EXPENSE_CATEGORIES:
        return TransactionType.EXPENSE
    return None


class FinancialTransactionQuerySet(models.QuerySet):
    """Custom QuerySet enforcing immutability (no permanent deletion) and financial filters."""

    def delete(self):
        raise ValidationError(
            _('Posted financial transactions cannot be permanently deleted. '
              'Void individual transactions instead to maintain an audit trail.')
        )

    def active(self):
        return self.filter(is_void=False)

    def voided(self):
        return self.filter(is_void=True)

    def incomes(self):
        return self.filter(transaction_type=TransactionType.INCOME)

    def expenses(self):
        return self.filter(transaction_type=TransactionType.EXPENSE)

    def liabilities(self):
        return self.filter(transaction_type=TransactionType.LIABILITY)


class FinancialTransaction(models.Model):
    """
    Immutable General Ledger transaction representing received income,
    paid expenses, or refundable security deposit liabilities.
    """
    transaction_type = models.CharField(
        _('Transaction Type'),
        max_length=20,
        choices=TransactionType.choices,
        db_index=True
    )
    category = models.CharField(
        _('Category'),
        max_length=40,
        choices=TransactionCategory.choices,
        db_index=True
    )
    amount = models.DecimalField(
        _('Amount (₹)'),
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text=_('Exact transaction amount in INR.')
    )
    transaction_date = models.DateField(
        _('Transaction Date'),
        default=timezone.localdate,
        db_index=True,
        help_text=_('Date the funds were received or paid.')
    )
    shop = models.ForeignKey(
        'rentals.Shop',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='financial_transactions',
        verbose_name=_('Related Shop'),
        help_text=_('Optional commercial shop associated with this transaction.')
    )
    lease = models.ForeignKey(
        'rentals.Lease',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='financial_transactions',
        verbose_name=_('Related Lease')
    )
    rent_payment = models.OneToOneField(
        'rentals.RentPayment',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='financial_transaction',
        verbose_name=_('Linked Rent Payment'),
        help_text=_('Automatically populated for rent payments to prevent double entry.')
    )
    payment_method = models.CharField(
        _('Payment Method'),
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.CASH
    )
    reference_number = models.CharField(
        _('Reference / Transaction Number'),
        max_length=100,
        blank=True,
        help_text=_('UPI ID, cheque number, invoice number, or bank reference.')
    )
    source_reference = models.CharField(
        _('Source Record Reference'),
        max_length=150,
        blank=True,
        help_text=_('Reference to originating source (e.g. Rent Payment #12, Security Deposit #5, Invoice #101).')
    )
    description = models.TextField(
        _('Description'),
        blank=True,
        help_text=_('Detailed description of the income or expense.')
    )
    receipt = models.FileField(
        _('Receipt Attachment'),
        upload_to='receipts/%Y/%m/',
        null=True,
        blank=True,
        validators=[FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png', 'webp'])],
        help_text=_('Optional bill or receipt (PDF, JPG, PNG, or WEBP).')
    )
    idempotency_key = models.CharField(
        _('Idempotency Key'),
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text=_('Unique submission token to prevent accidental duplicate entries.')
    )

    # Non-destructive audit trail for voiding erroneous entries
    is_void = models.BooleanField(
        _('Is Voided'),
        default=False,
        db_index=True,
        help_text=_('Voided transactions are excluded from balances but preserved for auditing.')
    )
    void_reason = models.TextField(
        _('Void Reason'),
        blank=True
    )
    voided_at = models.DateTimeField(
        _('Voided At'),
        null=True,
        blank=True
    )
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='voided_financial_transactions',
        verbose_name=_('Voided By')
    )

    # Audit metadata
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_financial_transactions',
        verbose_name=_('Created By')
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    objects = FinancialTransactionQuerySet.as_manager()

    class Meta:
        verbose_name = _('Financial Transaction')
        verbose_name_plural = _('Financial Transactions')
        ordering = ['-transaction_date', '-created_at']
        indexes = [
            models.Index(fields=['transaction_type', 'is_void']),
            models.Index(fields=['category', 'is_void']),
            models.Index(fields=['transaction_date', 'is_void']),
        ]

    def __str__(self):
        void_tag = ' [VOID]' if self.is_void else ''
        return f"{self.get_category_display()} - ₹{self.amount} ({self.transaction_date}){void_tag}"

    @property
    def is_deposit_liability(self):
        return self.transaction_type == TransactionType.LIABILITY

    @property
    def is_rent_linked(self):
        return self.rent_payment_id is not None

    def clean(self):
        super().clean()
        errors = {}

        # Normalize blank idempotency_key to None so unique constraint allows null
        if self.idempotency_key is not None and not str(self.idempotency_key).strip():
            self.idempotency_key = None

        # 1. Validate positive Decimal amount
        if self.amount is not None and self.amount <= Decimal('0.00'):
            errors['amount'] = _('Transaction amount must be greater than zero.')

        # 2. Enforce strict category -> transaction_type classification
        expected_type = get_expected_transaction_type(self.category)
        if expected_type and self.transaction_type != expected_type:
            if self.category in LIABILITY_CATEGORIES:
                errors['transaction_type'] = _(
                    'Refundable security deposits must be recorded as Liability, never as ordinary Revenue.'
                )
            else:
                errors['transaction_type'] = _(
                    'Category "{cat}" must have transaction type "{expected}".'
                ).format(cat=self.get_category_display(), expected=expected_type.label)

        # 3. Rule 1: Rental income must be linked to a RentPayment (prevent double entry)
        if self.category == TransactionCategory.RENTAL_INCOME and not self.rent_payment_id:
            errors['category'] = _(
                'Rental income cannot be recorded manually here. Record rent payments under '
                'Rent Management so rent is never recorded twice.'
            )

        if self.rent_payment_id:
            if self.category != TransactionCategory.RENTAL_INCOME:
                errors['category'] = _('Transactions linked to a Rent Payment must use category Rental Income.')
            existing = FinancialTransaction.objects.filter(rent_payment_id=self.rent_payment_id)
            if self.pk:
                existing = existing.exclude(pk=self.pk)
            if existing.exists():
                errors['rent_payment'] = _('This rent payment is already recorded in the financial ledger.')

        # 4. Rule 7: Duplicate submission guard via idempotency_key
        if self.idempotency_key:
            dup = FinancialTransaction.objects.filter(idempotency_key=self.idempotency_key)
            if self.pk:
                dup = dup.exclude(pk=self.pk)
            if dup.exists():
                errors['idempotency_key'] = _('Duplicate submission detected. This transaction has already been recorded.')

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.idempotency_key is not None and not str(self.idempotency_key).strip():
            self.idempotency_key = None
        if not kwargs.get('update_fields'):
            self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            _('Posted financial transactions cannot be permanently deleted. '
              'Void the transaction instead to maintain an audit trail.')
        )

    def void(self, reason, user=None):
        """
        Soft-void a posted financial transaction while retaining the immutable audit trail.
        If linked to a RentPayment, atomically voids the RentPayment and recalculates RentCharge.
        """
        cleaned_reason = (reason or '').strip()
        if not cleaned_reason:
            raise ValidationError({'void_reason': _('A reason is required to void a financial transaction.')})

        if self.is_void:
            raise ValidationError(_('This financial transaction is already voided.'))

        with transaction.atomic():
            self.is_void = True
            self.void_reason = cleaned_reason
            self.voided_at = timezone.now()
            self.voided_by = user
            super().save(update_fields=['is_void', 'void_reason', 'voided_at', 'voided_by', 'updated_at'])

            # Keep linked RentPayment & RentCharge strictly synchronized
            if self.rent_payment_id:
                rent_payment = self.rent_payment
                if not rent_payment.is_void:
                    rent_payment.void(reason=cleaned_reason, user=user)


class OpeningBalance(models.Model):
    """
    Tracks the opening financial balance of the ledger separately from everyday transactions.
    Used in: Available Balance = Opening Balance + Actual Income Received - Actual Expenses Paid.
    """
    amount = models.DecimalField(
        _('Opening Balance (₹)'),
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text=_('Starting balance in INR when initializing the ledger.')
    )
    as_of_date = models.DateField(
        _('As of Date'),
        default=timezone.localdate,
        help_text=_('Effective date of this opening balance.')
    )
    notes = models.TextField(
        _('Notes'),
        blank=True,
        help_text=_('Reason or explanation for opening balance or adjustments.')
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='opening_balances',
        verbose_name=_('Created / Updated By')
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('Opening Balance')
        verbose_name_plural = _('Opening Balances')
        ordering = ['-as_of_date', '-created_at']

    def __str__(self):
        return f"Opening Balance: ₹{self.amount} as of {self.as_of_date}"

    @classmethod
    def get_current(cls):
        """Return the latest OpeningBalance record, or None."""
        return cls.objects.order_by('-as_of_date', '-created_at').first()

    @classmethod
    def get_current_amount(cls):
        """Return the current active opening balance as Decimal."""
        latest = cls.get_current()
        return latest.amount if latest else Decimal('0.00')


# Central Transaction alias for direct reference
Transaction = FinancialTransaction
