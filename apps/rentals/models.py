"""
Models for Rental CRM: Shop, Tenant, and Lease management.
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class RentalStatus(models.TextChoices):
    """Rental status for a shop."""
    VACANT = 'vacant', _('Vacant')
    OCCUPIED = 'occupied', _('Occupied')


class LeaseStatus(models.TextChoices):
    """Status lifecycle for a lease agreement."""
    ACTIVE = 'active', _('Active')
    TERMINATED = 'terminated', _('Terminated')
    EXPIRED = 'expired', _('Expired')
    DRAFT = 'draft', _('Draft')


class PaymentStatus(models.TextChoices):
    """Payment status for monthly rent obligations."""
    PAID = 'paid', _('Paid')
    PARTIALLY_PAID = 'partially_paid', _('Partially Paid')
    PENDING = 'pending', _('Pending')
    OVERDUE = 'overdue', _('Overdue')


class PaymentMethod(models.TextChoices):
    """Accepted payment methods for rent collection."""
    CASH = 'cash', _('Cash')
    UPI = 'upi', _('UPI')
    BANK_TRANSFER = 'bank_transfer', _('Bank Transfer')
    OTHER = 'other', _('Other')


class Shop(models.Model):
    """
    Shop / Commercial unit representation.
    Designed for private commercial rental properties.
    """
    name_or_number = models.CharField(
        _('Shop Name / Number'),
        max_length=100,
        unique=True,
        help_text=_('Identifier such as Shop 1, Unit A, etc.')
    )
    description = models.TextField(
        _('Description'),
        blank=True,
        help_text=_('Details regarding dimensions, floor, facing, etc.')
    )
    address = models.TextField(
        _('Address'),
        blank=True,
        help_text=_('Physical address or landmark.')
    )
    monthly_rent = models.DecimalField(
        _('Base Monthly Rent (₹)'),
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text=_('Default asking or current monthly rental rate in INR.')
    )
    rental_status = models.CharField(
        _('Rental Status'),
        max_length=20,
        choices=RentalStatus.choices,
        default=RentalStatus.VACANT,
        help_text=_('Occupied when an active lease exists, Vacant otherwise.')
    )
    notes = models.TextField(
        _('Notes'),
        blank=True,
        help_text=_('Internal owner notes.')
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('Shop')
        verbose_name_plural = _('Shops')
        ordering = ['name_or_number']

    def __str__(self):
        return self.name_or_number

    @property
    def active_lease(self):
        """Return the current active lease if any."""
        return self.leases.filter(status=LeaseStatus.ACTIVE).select_related('tenant').first()

    @property
    def current_tenant(self):
        """Return the current occupying tenant if any."""
        active = self.active_lease
        return active.tenant if active else None

    def sync_rental_status(self, save=True):
        """Update rental status according to active leases."""
        has_active = self.leases.filter(status=LeaseStatus.ACTIVE).exists()
        new_status = RentalStatus.OCCUPIED if has_active else RentalStatus.VACANT
        if self.rental_status != new_status:
            self.rental_status = new_status
            if save and self.pk:
                Shop.objects.filter(pk=self.pk).update(
                    rental_status=new_status,
                    updated_at=timezone.now()
                )


class Tenant(models.Model):
    """
    Tenant profile model.
    Maintains tenant contact and identification data.
    """
    full_name = models.CharField(
        _('Full Name'),
        max_length=150
    )
    phone = models.CharField(
        _('Phone Number'),
        max_length=20,
        help_text=_('Primary contact number.')
    )
    email = models.EmailField(
        _('Email Address'),
        blank=True,
        help_text=_('Optional email for correspondence.')
    )
    address = models.TextField(
        _('Address'),
        blank=True,
        help_text=_('Permanent or residential address.')
    )
    identification_details = models.CharField(
        _('Identification Details'),
        max_length=255,
        blank=True,
        help_text=_('ID summary (e.g. Aadhaar: XXXX-XXXX-1234, PAN: ABCDE1234F). No sensitive files stored.')
    )
    notes = models.TextField(
        _('Notes'),
        blank=True,
        help_text=_('Internal notes regarding tenant.')
    )
    is_archived = models.BooleanField(
        _('Archived'),
        default=False,
        help_text=_('Archived tenants are hidden from active pickers but retain lease and payment history.')
    )
    archived_at = models.DateTimeField(
        _('Archived At'),
        null=True,
        blank=True
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('Tenant')
        verbose_name_plural = _('Tenants')
        ordering = ['full_name']

    def __str__(self):
        return self.full_name

    @property
    def active_lease(self):
        """Return the current active lease for this tenant if any."""
        return self.leases.filter(status=LeaseStatus.ACTIVE).select_related('shop').first()

    @property
    def current_shop(self):
        """Return the currently occupied shop if any."""
        active = self.active_lease
        return active.shop if active else None

    def archive(self):
        """Archive this tenant preserving all historical data."""
        self.is_archived = True
        self.archived_at = timezone.now()
        self.save(update_fields=['is_archived', 'archived_at', 'updated_at'])

    def unarchive(self):
        """Unarchive tenant."""
        self.is_archived = False
        self.archived_at = None
        self.save(update_fields=['is_archived', 'archived_at', 'updated_at'])


class Lease(models.Model):
    """
    Lease agreement connecting a Tenant to a Shop.
    Tracks rental terms, dates, and historical records.
    """
    shop = models.ForeignKey(
        Shop,
        on_delete=models.PROTECT,
        related_name='leases',
        verbose_name=_('Shop')
    )
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.PROTECT,
        related_name='leases',
        verbose_name=_('Tenant')
    )
    monthly_rent = models.DecimalField(
        _('Monthly Rent (₹)'),
        max_digits=12,
        decimal_places=2,
        help_text=_('Agreed monthly rental amount.')
    )
    security_deposit = models.DecimalField(
        _('Security Deposit (₹)'),
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text=_('Security deposit paid by tenant.')
    )
    start_date = models.DateField(
        _('Start Date'),
        help_text=_('Date when lease begins.')
    )
    end_date = models.DateField(
        _('End Date'),
        null=True,
        blank=True,
        help_text=_('Optional agreement end or renewal date.')
    )
    rent_due_day = models.PositiveSmallIntegerField(
        _('Rent Due Day'),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
        help_text=_('Day of the month rent is due (1 to 31).')
    )
    status = models.CharField(
        _('Lease Status'),
        max_length=20,
        choices=LeaseStatus.choices,
        default=LeaseStatus.ACTIVE
    )
    notes = models.TextField(
        _('Notes'),
        blank=True,
        help_text=_('Terms, special conditions, or remarks.')
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_leases',
        verbose_name=_('Created By')
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('Lease')
        verbose_name_plural = _('Leases')
        ordering = ['-start_date']

    def __str__(self):
        return f"{self.shop.name_or_number} - {self.tenant.full_name} ({self.get_status_display()})"

    def clean(self):
        super().clean()
        errors = {}

        # 1. Validate dates
        if self.start_date and self.end_date and self.end_date < self.start_date:
            errors['end_date'] = _('End date cannot be earlier than start date.')

        # 2. Prevent overlapping active leases for the same shop
        if self.status == LeaseStatus.ACTIVE and self.shop_id:
            overlapping = Lease.objects.filter(
                shop_id=self.shop_id,
                status=LeaseStatus.ACTIVE
            )
            if self.pk:
                overlapping = overlapping.exclude(pk=self.pk)

            if overlapping.exists():
                errors['__all__'] = _('This shop already has an active lease.')

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
        # Sync the shop rental status
        if self.shop_id:
            self.shop.sync_rental_status()

    def delete(self, *args, **kwargs):
        shop = self.shop
        super().delete(*args, **kwargs)
        if shop:
            shop.sync_rental_status()


class RentCharge(models.Model):
    """
    Monthly rent obligation generated for a lease.
    Represents an accrued receivable (obligation), not received income.
    """
    lease = models.ForeignKey(
        Lease,
        on_delete=models.PROTECT,
        related_name='rent_charges',
        verbose_name=_('Lease')
    )
    billing_month = models.DateField(
        _('Billing Month'),
        help_text=_('Normalized to the 1st of the month (e.g. 2026-11-01).')
    )
    due_date = models.DateField(
        _('Due Date'),
        help_text=_('Date by which this rent obligation must be settled.')
    )
    amount_due = models.DecimalField(
        _('Amount Due (₹)'),
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text=_('Total rent amount charged for this month.')
    )
    amount_paid = models.DecimalField(
        _('Amount Paid (₹)'),
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text=_('Total actual money received against this charge.')
    )
    status = models.CharField(
        _('Payment Status'),
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
        db_index=True
    )
    notes = models.TextField(
        _('Notes'),
        blank=True,
        help_text=_('Optional remarks or special billing notes.')
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('Rent Charge')
        verbose_name_plural = _('Rent Charges')
        ordering = ['-billing_month', 'lease__shop__name_or_number']
        constraints = [
            models.UniqueConstraint(
                fields=['lease', 'billing_month'],
                name='unique_lease_billing_month'
            )
        ]

    def __str__(self):
        month_str = self.billing_month.strftime('%B %Y') if self.billing_month else ''
        return f"{self.lease.shop.name_or_number} - {month_str} (₹{self.amount_due})"

    @property
    def pending_amount(self):
        """Returns remaining pending balance. Never negative."""
        return max(Decimal('0.00'), self.amount_due - self.amount_paid)

    def clean(self):
        super().clean()
        # Prevent duplicate monthly charge for the same lease
        if self.lease_id and self.billing_month:
            # Normalize to 1st of the month if not already
            if self.billing_month.day != 1:
                self.billing_month = self.billing_month.replace(day=1)

            qs = RentCharge.objects.filter(lease_id=self.lease_id, billing_month=self.billing_month)
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError(_('A rent charge already exists for this lease and billing month.'))

    def update_status(self, save=True):
        """
        Recalculate amount_paid from non-void payments and update status.
        Only valid payments count towards actual received income.
        """
        total = self.payments.filter(is_void=False).aggregate(
            total_sum=models.Sum('amount')
        )['total_sum'] or Decimal('0.00')

        self.amount_paid = total
        today = timezone.localdate()

        if self.amount_paid >= self.amount_due:
            self.status = PaymentStatus.PAID
        elif self.amount_paid > Decimal('0.00'):
            self.status = PaymentStatus.PARTIALLY_PAID
        elif today > self.due_date:
            self.status = PaymentStatus.OVERDUE
        else:
            self.status = PaymentStatus.PENDING

        if save and self.pk:
            RentCharge.objects.filter(pk=self.pk).update(
                amount_paid=self.amount_paid,
                status=self.status,
                updated_at=timezone.now()
            )

    def save(self, *args, **kwargs):
        if self.billing_month and self.billing_month.day != 1:
            self.billing_month = self.billing_month.replace(day=1)
        self.clean()
        # Set initial status if new
        if not self.pk and self.status == PaymentStatus.PENDING:
            today = timezone.localdate()
            if self.due_date and today > self.due_date:
                self.status = PaymentStatus.OVERDUE
        super().save(*args, **kwargs)


class RentPayment(models.Model):
    """
    Actual money received for a RentCharge.
    Financial invariant: only non-void payments count as received income.
    Voiding preserves full audit trail.
    """
    rent_charge = models.ForeignKey(
        RentCharge,
        on_delete=models.PROTECT,
        related_name='payments',
        verbose_name=_('Rent Charge')
    )
    payment_date = models.DateField(
        _('Payment Date'),
        default=timezone.localdate,
        help_text=_('Date when funds were received.')
    )
    amount = models.DecimalField(
        _('Amount (₹)'),
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text=_('Amount received in INR.')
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
        help_text=_('UPI reference ID, cheque number, or bank transaction ID.')
    )
    notes = models.TextField(
        _('Notes'),
        blank=True,
        help_text=_('Remarks regarding the payment.')
    )
    is_void = models.BooleanField(
        _('Is Voided'),
        default=False,
        help_text=_('Voided payments do not count toward rent received but retain an audit record.')
    )
    void_reason = models.TextField(
        _('Void Reason'),
        blank=True,
        help_text=_('Required reason why this payment record was voided.')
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
        related_name='voided_rent_payments',
        verbose_name=_('Voided By')
    )
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_rent_payments',
        verbose_name=_('Recorded By')
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('Rent Payment')
        verbose_name_plural = _('Rent Payments')
        ordering = ['-payment_date', '-created_at']

    def __str__(self):
        status_str = " [VOID]" if self.is_void else ""
        return f"₹{self.amount} via {self.get_payment_method_display()} on {self.payment_date}{status_str}"

    def void(self, reason, user=None):
        """
        Soft-void the payment, preserving historical audit record.
        Atomically recalculates the associated rent charge and voids the linked ledger entry.
        """
        with transaction.atomic():
            if self.rent_charge_id:
                # Row-level lock on the rent charge prevents race conditions during concurrent updates
                RentCharge.objects.select_for_update().filter(pk=self.rent_charge_id).first()
            self.is_void = True
            self.void_reason = reason
            self.voided_at = timezone.now()
            self.voided_by = user
            super().save(update_fields=['is_void', 'void_reason', 'voided_at', 'voided_by', 'updated_at'])
            if self.rent_charge_id:
                self.rent_charge.update_status()
            from apps.finance.services import sync_rent_payment_to_ledger
            sync_rent_payment_to_ledger(self)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.rent_charge_id:
                # Row-level lock on the rent charge prevents race conditions during concurrent updates
                RentCharge.objects.select_for_update().filter(pk=self.rent_charge_id).first()
            super().save(*args, **kwargs)
            if self.rent_charge_id:
                self.rent_charge.update_status()
                from apps.finance.services import sync_rent_payment_to_ledger
                sync_rent_payment_to_ledger(self)

    def delete(self, *args, **kwargs):
        rent_charge = self.rent_charge
        super().delete(*args, **kwargs)
        if rent_charge:
            rent_charge.update_status()

