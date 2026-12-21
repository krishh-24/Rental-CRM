"""
Forms for Rentals app (Shop, Tenant, and Lease management).
"""
from django import forms
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin

from .models import (
    Lease,
    RentPayment,
    Shop,
    Tenant,
)


class ShopForm(BootstrapFormMixin, forms.ModelForm):
    """Form to create or update a shop."""

    class Meta:
        model = Shop
        fields = [
            'name_or_number',
            'monthly_rent',
            'rental_status',
            'description',
            'address',
            'notes',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'address': forms.Textarea(attrs={'rows': 2}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name_or_number'].widget.attrs.update({
            'placeholder': _('e.g. Shop 1, Unit A, Ground Floor 2')
        })
        self.fields['monthly_rent'].widget.attrs.update({
            'placeholder': _('e.g. 15000.00'),
            'step': '100'
        })


class TenantForm(BootstrapFormMixin, forms.ModelForm):
    """Form to create or update a tenant."""

    class Meta:
        model = Tenant
        fields = [
            'full_name',
            'phone',
            'email',
            'identification_details',
            'address',
            'notes',
        ]
        widgets = {
            'address': forms.Textarea(attrs={'rows': 2}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['full_name'].widget.attrs.update({
            'placeholder': _('Enter tenant full name')
        })
        self.fields['phone'].widget.attrs.update({
            'placeholder': _('10-digit mobile number')
        })
        self.fields['identification_details'].widget.attrs.update({
            'placeholder': _('e.g. Aadhaar: XXXX-XXXX-1234 or PAN')
        })


class LeaseForm(BootstrapFormMixin, forms.ModelForm):
    """Form to create or update a lease agreement."""

    class Meta:
        model = Lease
        fields = [
            'shop',
            'tenant',
            'monthly_rent',
            'security_deposit',
            'start_date',
            'end_date',
            'rent_due_day',
            'status',
            'notes',
        ]
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # By default only show non-archived tenants
        tenant_qs = Tenant.objects.filter(is_archived=False)
        if self.instance and self.instance.pk and self.instance.tenant_id:
            tenant_qs = Tenant.objects.filter(models.Q(is_archived=False) | models.Q(pk=self.instance.tenant_id))
        self.fields['tenant'].queryset = tenant_qs

        # When creating a new lease, if shop has default monthly_rent, hint it
        self.fields['monthly_rent'].widget.attrs.update({
            'placeholder': _('Agreed monthly rent amount (₹)'),
            'step': '100'
        })
        self.fields['security_deposit'].widget.attrs.update({
            'placeholder': _('Security deposit amount (₹)'),
            'step': '500'
        })
        self.fields['rent_due_day'].widget.attrs.update({
            'min': 1,
            'max': 31,
            'placeholder': _('1-31')
        })

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')

        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', _('End date cannot be earlier than start date.'))

        return cleaned_data


class RentPaymentForm(BootstrapFormMixin, forms.ModelForm):
    """Form to record a payment against a rent charge."""

    class Meta:
        model = RentPayment
        fields = [
            'payment_date',
            'amount',
            'payment_method',
            'reference_number',
            'notes',
        ]
        widgets = {
            'payment_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.initial.get('payment_date') and not (self.instance and self.instance.pk):
            self.initial['payment_date'] = timezone.localdate()
        self.fields['amount'].widget.attrs.update({
            'placeholder': _('Enter amount received (₹)'),
            'step': '1'
        })
        self.fields['reference_number'].widget.attrs.update({
            'placeholder': _('e.g. UPI Ref / Cheque No / Bank Txn ID (optional)')
        })
        self.fields['notes'].widget.attrs.update({
            'placeholder': _('Optional payment notes (e.g. handed over cash to owner)')
        })


class VoidPaymentForm(BootstrapFormMixin, forms.Form):
    """Form to record an audit trail reason when voiding an erroneous payment."""
    void_reason = forms.CharField(
        label=_('Reason for Voiding'),
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': _('Provide the reason for voiding this payment (e.g., entered wrong amount, duplicate entry, cheque bounced)...')
        }),
        required=True,
        help_text=_('This record will NOT be deleted; it will be marked VOID and excluded from income calculations.')
    )


class GenerateChargesForm(BootstrapFormMixin, forms.Form):
    """Form to manually trigger or schedule monthly rent charge generation."""
    month = forms.CharField(
        label=_('Billing Month (YYYY-MM)'),
        widget=forms.TextInput(attrs={
            'type': 'month',
            'placeholder': 'YYYY-MM'
        }),
        required=False,
        help_text=_('Leave blank for current calendar month.')
    )

