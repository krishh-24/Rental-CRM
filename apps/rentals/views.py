"""
Views for Rentals app (Shop, Tenant, and Lease management).
"""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import models
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
    View,
)

from apps.core.views import OwnerRequiredMixin

from .forms import (
    GenerateChargesForm,
    LeaseForm,
    RentPaymentForm,
    ShopForm,
    TenantForm,
    VoidPaymentForm,
)
from .models import (
    Lease,
    LeaseStatus,
    PaymentStatus,
    RentalStatus,
    RentCharge,
    RentPayment,
    Shop,
    Tenant,
)
from .services import generate_monthly_rent_charges

# ========================================================
# SHOP VIEWS
# ========================================================

class ShopListView(LoginRequiredMixin, ListView):
    """List all shops with search, status filtering, and statistics."""
    model = Shop
    template_name = 'rentals/shop_list.html'
    context_object_name = 'shops'
    paginate_by = 15

    def get_queryset(self):
        qs = Shop.objects.all().prefetch_related('leases__tenant')
        search_query = self.request.GET.get('q', '').strip()
        status_filter = self.request.GET.get('status', '').strip().lower()

        if search_query:
            qs = qs.filter(
                Q(name_or_number__icontains=search_query) |
                Q(description__icontains=search_query) |
                Q(address__icontains=search_query)
            )

        if status_filter in [RentalStatus.VACANT, RentalStatus.OCCUPIED]:
            qs = qs.filter(rental_status=status_filter)

        return qs.order_by('name_or_number')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_shops = Shop.objects.all()
        context['total_shops'] = all_shops.count()
        context['occupied_shops'] = all_shops.filter(rental_status=RentalStatus.OCCUPIED).count()
        context['vacant_shops'] = all_shops.filter(rental_status=RentalStatus.VACANT).count()
        context['search_query'] = self.request.GET.get('q', '')
        context['current_status'] = self.request.GET.get('status', '')
        return context


class ShopCreateView(LoginRequiredMixin, CreateView):
    """Create a new shop."""
    model = Shop
    form_class = ShopForm
    template_name = 'rentals/shop_form.html'
    success_url = reverse_lazy('rentals:shop_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Shop "{name}" has been added successfully.').format(name=self.object.name_or_number)
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Add New Shop')
        context['submit_text'] = _('Save Shop')
        return context


class ShopDetailView(LoginRequiredMixin, DetailView):
    """View shop details, active lease, and lease history."""
    model = Shop
    template_name = 'rentals/shop_detail.html'
    context_object_name = 'shop'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_lease'] = self.object.active_lease
        context['lease_history'] = self.object.leases.select_related('tenant').order_by('-start_date')
        return context


class ShopUpdateView(LoginRequiredMixin, UpdateView):
    """Edit an existing shop."""
    model = Shop
    form_class = ShopForm
    template_name = 'rentals/shop_form.html'

    def get_success_url(self):
        return reverse('rentals:shop_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Shop "{name}" has been updated successfully.').format(name=self.object.name_or_number)
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Edit Shop - {name}').format(name=self.object.name_or_number)
        context['submit_text'] = _('Update Shop')
        return context


class ShopDeleteView(LoginRequiredMixin, OwnerRequiredMixin, DeleteView):
    """Delete a shop if no active lease prevents it (Owner only)."""
    model = Shop
    template_name = 'rentals/shop_confirm_delete.html'
    success_url = reverse_lazy('rentals:shop_list')
    context_object_name = 'shop'

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self.object.leases.filter(status=LeaseStatus.ACTIVE).exists():
            messages.error(
                request,
                _('Cannot delete Shop "{name}" while it has an active lease. Please terminate the lease first.')
                .format(name=self.object.name_or_number)
            )
            return redirect('rentals:shop_detail', pk=self.object.pk)

        name = self.object.name_or_number
        messages.success(request, _('Shop "{name}" was successfully deleted.').format(name=name))
        return super().post(request, *args, **kwargs)


# ========================================================
# TENANT VIEWS
# ========================================================

class TenantListView(LoginRequiredMixin, ListView):
    """List tenants with search and archived filter."""
    model = Tenant
    template_name = 'rentals/tenant_list.html'
    context_object_name = 'tenants'
    paginate_by = 15

    def get_queryset(self):
        status_filter = self.request.GET.get('status', 'active').strip().lower()
        search_query = self.request.GET.get('q', '').strip()

        if status_filter == 'archived':
            qs = Tenant.objects.filter(is_archived=True)
        elif status_filter == 'all':
            qs = Tenant.objects.all()
        else:  # default 'active'
            qs = Tenant.objects.filter(is_archived=False)

        if search_query:
            qs = qs.filter(
                Q(full_name__icontains=search_query) |
                Q(phone__icontains=search_query) |
                Q(email__icontains=search_query) |
                Q(identification_details__icontains=search_query)
            )

        return qs.prefetch_related('leases__shop').order_by('full_name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_tenants = Tenant.objects.all()
        context['total_tenants'] = all_tenants.count()
        context['active_tenants'] = all_tenants.filter(is_archived=False).count()
        context['archived_tenants'] = all_tenants.filter(is_archived=True).count()
        context['search_query'] = self.request.GET.get('q', '')
        context['current_status'] = self.request.GET.get('status', 'active')
        return context


class TenantCreateView(LoginRequiredMixin, CreateView):
    """Create a new tenant."""
    model = Tenant
    form_class = TenantForm
    template_name = 'rentals/tenant_form.html'
    success_url = reverse_lazy('rentals:tenant_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Tenant "{name}" has been registered successfully.').format(name=self.object.full_name)
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Add New Tenant')
        context['submit_text'] = _('Save Tenant')
        return context


class TenantDetailView(LoginRequiredMixin, DetailView):
    """View tenant details and lease history."""
    model = Tenant
    template_name = 'rentals/tenant_detail.html'
    context_object_name = 'tenant'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_lease'] = self.object.active_lease
        context['lease_history'] = self.object.leases.select_related('shop').order_by('-start_date')
        return context


class TenantUpdateView(LoginRequiredMixin, UpdateView):
    """Edit tenant details."""
    model = Tenant
    form_class = TenantForm
    template_name = 'rentals/tenant_form.html'

    def get_success_url(self):
        return reverse('rentals:tenant_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Tenant "{name}" has been updated successfully.').format(name=self.object.full_name)
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Edit Tenant - {name}').format(name=self.object.full_name)
        context['submit_text'] = _('Update Tenant')
        return context


class TenantArchiveToggleView(LoginRequiredMixin, View):
    """Toggle tenant archive state without deleting any historical records."""

    def post(self, request, pk):
        tenant = get_object_or_404(Tenant, pk=pk)
        if tenant.is_archived:
            tenant.unarchive()
            messages.success(request, _('Tenant "{name}" has been unarchived.').format(name=tenant.full_name))
        else:
            tenant.archive()
            messages.info(
                request,
                _('Tenant "{name}" has been archived. All past leases and records remain preserved.')
                .format(name=tenant.full_name)
            )

        return redirect('rentals:tenant_detail', pk=tenant.pk)


# ========================================================
# LEASE VIEWS
# ========================================================

class LeaseListView(LoginRequiredMixin, ListView):
    """List leases with status filter and search."""
    model = Lease
    template_name = 'rentals/lease_list.html'
    context_object_name = 'leases'
    paginate_by = 15

    def get_queryset(self):
        qs = Lease.objects.select_related('shop', 'tenant')
        search_query = self.request.GET.get('q', '').strip()
        status_filter = self.request.GET.get('status', '').strip().lower()

        if search_query:
            qs = qs.filter(
                Q(shop__name_or_number__icontains=search_query) |
                Q(tenant__full_name__icontains=search_query)
            )

        if status_filter in dict(LeaseStatus.choices):
            qs = qs.filter(status=status_filter)

        return qs.order_by('-start_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['total_leases'] = Lease.objects.count()
        context['active_leases'] = Lease.objects.filter(status=LeaseStatus.ACTIVE).count()
        context['search_query'] = self.request.GET.get('q', '')
        context['current_status'] = self.request.GET.get('status', '')
        return context


class LeaseCreateView(LoginRequiredMixin, CreateView):
    """Create a new lease agreement."""
    model = Lease
    form_class = LeaseForm
    template_name = 'rentals/lease_form.html'

    def get_initial(self):
        initial = super().get_initial()
        initial['start_date'] = timezone.now().date()
        shop_id = self.request.GET.get('shop')
        tenant_id = self.request.GET.get('tenant')

        if shop_id:
            shop = Shop.objects.filter(pk=shop_id).first()
            if shop:
                initial['shop'] = shop
                if shop.monthly_rent:
                    initial['monthly_rent'] = shop.monthly_rent
                    initial['security_deposit'] = shop.monthly_rent * 2

        if tenant_id:
            tenant = Tenant.objects.filter(pk=tenant_id).first()
            if tenant:
                initial['tenant'] = tenant

        return initial

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Lease for {shop} with {tenant} created successfully.')
            .format(shop=self.object.shop.name_or_number, tenant=self.object.tenant.full_name)
        )
        return response

    def get_success_url(self):
        return reverse('rentals:lease_detail', kwargs={'pk': self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('New Lease Agreement')
        context['submit_text'] = _('Create Lease')
        return context


class LeaseDetailView(LoginRequiredMixin, DetailView):
    """View lease details."""
    model = Lease
    template_name = 'rentals/lease_detail.html'
    context_object_name = 'lease'


class LeaseUpdateView(LoginRequiredMixin, UpdateView):
    """Edit an existing lease."""
    model = Lease
    form_class = LeaseForm
    template_name = 'rentals/lease_form.html'

    def get_success_url(self):
        return reverse('rentals:lease_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Lease for {shop} updated successfully.').format(shop=self.object.shop.name_or_number)
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Edit Lease - {shop}').format(shop=self.object.shop.name_or_number)
        context['submit_text'] = _('Update Lease')
        return context


class LeaseTerminateView(LoginRequiredMixin, View):
    """Terminate an active lease agreement."""

    def post(self, request, pk):
        lease = get_object_or_404(Lease, pk=pk)
        lease.status = LeaseStatus.TERMINATED
        lease.save()

        messages.info(
            request,
            _('Lease for {shop} has been terminated. Shop status is now Vacant.')
            .format(shop=lease.shop.name_or_number)
        )
        return redirect('rentals:lease_detail', pk=lease.pk)


# ========================================================
# RENT MANAGEMENT & INCOME TRACKING VIEWS
# ========================================================

class RentChargeListView(LoginRequiredMixin, ListView):
    """List all rent obligations (RentCharge) with filtering, search, and income overview."""
    model = RentCharge
    template_name = 'rentals/rent_charge_list.html'
    context_object_name = 'charges'
    paginate_by = 20

    def get_queryset(self):
        qs = RentCharge.objects.select_related('lease__shop', 'lease__tenant').all()
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip().lower()
        month = self.request.GET.get('month', '').strip()

        if q:
            qs = qs.filter(
                Q(lease__shop__name_or_number__icontains=q) |
                Q(lease__tenant__full_name__icontains=q)
            )

        if status in [PaymentStatus.PAID, PaymentStatus.PARTIALLY_PAID, PaymentStatus.PENDING, PaymentStatus.OVERDUE]:
            qs = qs.filter(status=status)

        if month:
            try:
                parts = month.split('-')
                if len(parts) == 2:
                    qs = qs.filter(billing_month__year=int(parts[0]), billing_month__month=int(parts[1]))
            except ValueError:
                pass

        return qs.order_by('-billing_month', 'lease__shop__name_or_number')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        qs = self.get_queryset()

        # Update any pending charges that might be overdue today
        today = timezone.localdate()
        for charge in qs:
            if charge.status == PaymentStatus.PENDING and charge.due_date < today and charge.amount_paid == 0:
                charge.status = PaymentStatus.OVERDUE
                RentCharge.objects.filter(pk=charge.pk).update(status=PaymentStatus.OVERDUE)

        # Overview statistics
        # Rent due is total obligation
        # Rent collected is actual received money
        totals = RentCharge.objects.aggregate(
            total_due=models.Sum('amount_due'),
            total_collected=models.Sum('amount_paid'),
        )
        total_due = totals['total_due'] or Decimal('0.00')
        total_collected = totals['total_collected'] or Decimal('0.00')
        total_pending = max(Decimal('0.00'), total_due - total_collected)
        overdue_count = RentCharge.objects.filter(status=PaymentStatus.OVERDUE).count()

        context['total_due'] = total_due
        context['total_collected'] = total_collected
        context['total_pending'] = total_pending
        context['overdue_count'] = overdue_count

        context['search_query'] = self.request.GET.get('q', '')
        context['current_status'] = self.request.GET.get('status', '')
        context['current_month'] = self.request.GET.get('month', '')
        context['payment_statuses'] = PaymentStatus.choices
        context['generate_form'] = GenerateChargesForm()
        return context


class RentChargeDetailView(LoginRequiredMixin, DetailView):
    """View details of a monthly rent obligation, payment history, and actions."""
    model = RentCharge
    template_name = 'rentals/rent_charge_detail.html'
    context_object_name = 'charge'

    def get_object(self, queryset=None):
        charge = super().get_object(queryset=queryset)
        charge.update_status(save=True)
        return charge

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['payments'] = self.object.payments.select_related('recorded_by', 'voided_by').order_by('-payment_date', '-created_at')
        context['active_payments'] = self.object.payments.filter(is_void=False)
        context['voided_payments'] = self.object.payments.filter(is_void=True)
        return context


class RentPaymentCreateView(LoginRequiredMixin, CreateView):
    """Record an incoming rent payment against a RentCharge."""
    model = RentPayment
    form_class = RentPaymentForm
    template_name = 'rentals/rent_payment_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.charge = get_object_or_404(RentCharge, pk=self.kwargs['charge_pk'])
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        payment = form.save(commit=False)
        payment.rent_charge = self.charge
        payment.recorded_by = self.request.user
        payment.save()

        messages.success(
            self.request,
            _('Payment of ₹{amount} recorded successfully for {shop}.')
            .format(amount=payment.amount, shop=self.charge.lease.shop.name_or_number)
        )
        return redirect('rentals:rent_charge_detail', pk=self.charge.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['charge'] = self.charge
        context['title'] = _('Record Rent Payment - {shop}').format(shop=self.charge.lease.shop.name_or_number)
        context['submit_text'] = _('Record Payment')
        return context


class RentPaymentVoidView(LoginRequiredMixin, OwnerRequiredMixin, View):
    """Soft-void an erroneous rent payment with audit reason (Owner only)."""

    def get(self, request, pk):
        payment = get_object_or_404(RentPayment, pk=pk)
        if payment.is_void:
            messages.warning(request, _('This payment record has already been voided.'))
            return redirect('rentals:rent_charge_detail', pk=payment.rent_charge_id)

        form = VoidPaymentForm()
        return render(request, 'rentals/rent_payment_void.html', {
            'payment': payment,
            'charge': payment.rent_charge,
            'form': form
        })

    def post(self, request, pk):
        payment = get_object_or_404(RentPayment, pk=pk)
        if payment.is_void:
            messages.warning(request, _('This payment record has already been voided.'))
            return redirect('rentals:rent_charge_detail', pk=payment.rent_charge_id)

        form = VoidPaymentForm(request.POST)
        if form.is_valid():
            reason = form.cleaned_data['void_reason']
            payment.void(reason=reason, user=request.user)
            messages.info(
                request,
                _('Payment of ₹{amount} has been voided. Rent charge recalculated.')
                .format(amount=payment.amount)
            )
            return redirect('rentals:rent_charge_detail', pk=payment.rent_charge_id)

        return render(request, 'rentals/rent_payment_void.html', {
            'payment': payment,
            'charge': payment.rent_charge,
            'form': form
        })


class GenerateRentChargesView(LoginRequiredMixin, View):
    """Trigger generation of monthly rent charges for active leases."""

    def post(self, request):
        month_str = request.POST.get('month', '').strip()
        year = None
        month = None
        if month_str:
            try:
                parts = month_str.split('-')
                if len(parts) == 2:
                    year = int(parts[0])
                    month = int(parts[1])
            except ValueError:
                pass

        created_count, skipped_count = generate_monthly_rent_charges(year=year, month=month)
        messages.success(
            request,
            _('{created} monthly rent charges generated, {skipped} existing skipped.')
            .format(created=created_count, skipped=skipped_count)
        )
        return redirect('rentals:rent_charge_list')

