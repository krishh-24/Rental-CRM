"""
Views for Rental CRM core app.

Authentication views (login, logout) and user management views.
All views use Django's built-in authentication system with custom templates.
"""
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    UpdateView,
    View,
)

from .forms import (
    AuthenticationForm,
    FamilyMemberRegistrationForm,
    OwnerCreationForm,
    PasswordChangeForm,
    UserAdminChangeForm,
    UserChangeForm,
    UserCreationForm,
)
from .models import ApprovalStatus, Role, User

# ========================================
# Authentication Views
# ========================================

class LoginView(View):
    """
    Custom login view using Django's authentication system.
    Supports login via email or username.
    """
    template_name = 'core/login.html'
    form_class = AuthenticationForm

    def get(self, request):
        if request.user.is_authenticated:
            if not request.user.is_approved:
                return redirect('core:access_status')
            return redirect('dashboard')
        # If no owner exists yet, guide directly to initial setup
        if not User.objects.filter(role=Role.OWNER).exists():
            messages.info(request, _('Welcome! No owner account exists yet. Please set up your owner account.'))
            return redirect('core:owner_setup')
        form = self.form_class(request)
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        if not User.objects.filter(role=Role.OWNER).exists():
            return redirect('core:owner_setup')
        form = self.form_class(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if not user.is_approved:
                return redirect('core:access_status')
            messages.success(request, _('Welcome back, {name}!').format(
                name=user.get_full_name() or user.username
            ))
            next_url = request.GET.get('next') or 'dashboard'
            return redirect(next_url)
        return render(request, self.template_name, {'form': form})


class RegisterView(View):
    """Public self-registration view for family members requesting access."""

    template_name = 'core/register.html'
    form_class = FamilyMemberRegistrationForm

    def get(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard' if request.user.is_approved else 'core:access_status')
        if not User.objects.filter(role=Role.OWNER).exists():
            return redirect('core:owner_setup')
        return render(request, self.template_name, {'form': self.form_class()})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard' if request.user.is_approved else 'core:access_status')
        if not User.objects.filter(role=Role.OWNER).exists():
            return redirect('core:owner_setup')
        form = self.form_class(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='apps.core.backends.EmailOrUsernameModelBackend')
            messages.info(
                request,
                _('Your access request has been submitted. Please wait for the owner to approve your account.')
            )
            return redirect('core:access_status')
        return render(request, self.template_name, {'form': form})


class AccessStatusView(LoginRequiredMixin, View):
    """Status page displayed to authenticated users waiting for approval or rejected."""

    template_name = 'core/access_status.html'

    def get(self, request):
        if request.user.is_approved:
            return redirect('dashboard')
        return render(request, self.template_name, {
            'user': request.user,
            'is_pending': request.user.approval_status == ApprovalStatus.PENDING,
            'is_rejected': request.user.approval_status == ApprovalStatus.REJECTED,
        })


class LogoutView(View):
    """Custom logout view."""

    def get(self, request):
        logout(request)
        messages.info(request, _('You have been logged out successfully.'))
        return redirect('login')


# ========================================
# Dashboard View
# ========================================

@login_required
def dashboard(request):
    """Main dashboard view with financial analytics, charts, and operational metrics."""
    from apps.finance.services import get_dashboard_analytics, get_financial_summary

    period = request.GET.get('period', 'this_month')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')

    analytics = get_dashboard_analytics(period=period, date_from=date_from, date_to=date_to)
    finance_summary = get_financial_summary()

    context = {
        'user': request.user,
        'permissions': request.user.get_permissions_summary(),
        'analytics': analytics,
        'finance_summary': finance_summary,
        'period': analytics['period'],
        'date_from': date_from,
        'date_to': date_to,
        'filter_start': analytics['filter_start'],
        'filter_end': analytics['filter_end'],
        'total_available_balance': analytics['total_available_balance'],
        'total_income_this_month': analytics['total_income_this_month'],
        'total_expenses_this_month': analytics['total_expenses_this_month'],
        'pending_rent': analytics['pending_rent'],
        'total_occupied_shops': analytics['total_occupied_shops'],
        'total_vacant_shops': analytics['total_vacant_shops'],
        'total_shops': analytics['total_shops'],
        'occupancy_rate': analytics['occupancy_rate'],
        'pending_access_requests': (
            User.objects.filter(
                role=Role.FAMILY_MEMBER,
                approval_status=ApprovalStatus.PENDING,
            ).count()
            if request.user.is_owner else 0
        ),
    }
    return render(request, 'core/dashboard.html', context)


@login_required
def protected_media_serve(request, path):
    """
    Serve uploaded media files (receipts, attachments) securely.
    Guarantees that only authenticated users can access uploaded receipts.
    Prevents directory traversal attacks using safe_join.
    """
    import mimetypes
    import os

    from django.conf import settings
    from django.core.exceptions import SuspiciousOperation
    from django.http import Http404, HttpResponse
    from django.utils._os import safe_join

    try:
        full_path = safe_join(str(settings.MEDIA_ROOT), path)
    except (ValueError, SuspiciousOperation):
        raise Http404("Invalid media path.")

    if not os.path.exists(full_path) or not os.path.isfile(full_path):
        raise Http404("Requested media file does not exist.")

    content_type, _ = mimetypes.guess_type(full_path)
    with open(full_path, 'rb') as f:
        response = HttpResponse(f.read(), content_type=content_type or 'application/octet-stream')
    return response


class OwnerRequiredMixin(UserPassesTestMixin):
    """Mixin to restrict access to owners only."""

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_owner

    def handle_no_permission(self):
        messages.error(self.request, _('You do not have permission to access this page.'))
        return redirect('dashboard')


class UserListView(OwnerRequiredMixin, ListView):
    """List all family member accounts (owner only)."""

    model = User
    template_name = 'core/user_list.html'
    context_object_name = 'users'
    paginate_by = 20

    def get_queryset(self):
        # Show all family members (both owner-created and self-registered)
        return User.objects.filter(
            role=Role.FAMILY_MEMBER
        ).select_related('created_by', 'approved_by').order_by('-date_joined')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_members = self.get_queryset()
        context['total_family_members'] = all_members.count()
        context['active_family_members'] = all_members.filter(
            is_active=True,
            approval_status=ApprovalStatus.APPROVED,
        ).count()
        context['pending_requests'] = all_members.filter(
            approval_status=ApprovalStatus.PENDING
        )
        context['pending_requests_count'] = context['pending_requests'].count()
        return context


class UserCreateView(OwnerRequiredMixin, CreateView):
    """Create a new family member account (owner only)."""

    model = User
    form_class = UserCreationForm
    template_name = 'core/user_form.html'
    success_url = reverse_lazy('core:user_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request_user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Family member "{name}" has been created successfully.').format(
                name=self.object.get_full_name()
            )
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Add Family Member')
        context['submit_text'] = _('Create Account')
        return context


class UserDetailView(OwnerRequiredMixin, DetailView):
    """View family member details (owner only)."""

    model = User
    template_name = 'core/user_detail.html'
    context_object_name = 'family_member'

    def get_queryset(self):
        return User.objects.filter(
            role=Role.FAMILY_MEMBER
        ).select_related('created_by', 'approved_by')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['permissions'] = self.object.get_permissions_summary()
        return context


class UserUpdateView(OwnerRequiredMixin, UpdateView):
    """Update family member account (owner only)."""

    model = User
    form_class = UserAdminChangeForm
    template_name = 'core/user_form.html'
    success_url = reverse_lazy('core:user_list')

    def get_queryset(self):
        return User.objects.filter(
            role=Role.FAMILY_MEMBER
        )

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Family member "{name}" has been updated.').format(
                name=self.object.get_full_name()
            )
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Edit Family Member')
        context['submit_text'] = _('Save Changes')
        return context


class UserToggleActiveView(OwnerRequiredMixin, View):
    """Toggle family member active status (owner only)."""

    def post(self, request, pk):
        family_member = get_object_or_404(
            User,
            pk=pk,
            role=Role.FAMILY_MEMBER
        )

        family_member.is_active = not family_member.is_active
        family_member.save(update_fields=['is_active'])

        status = _('activated') if family_member.is_active else _('deactivated')
        messages.success(
            request,
            _('Family member "{name}" has been {status}.').format(
                name=family_member.get_full_name(),
                status=status
            )
        )
        return redirect('core:user_list')


class UserApproveView(OwnerRequiredMixin, View):
    """Approve a pending or rejected family member access request (owner only)."""

    def post(self, request, pk):
        family_member = get_object_or_404(User, pk=pk, role=Role.FAMILY_MEMBER)
        family_member.approve(by_user=request.user)
        messages.success(
            request,
            _('Access approved for "{name}". They can now access the CRM dashboard.').format(
                name=family_member.get_full_name() or family_member.username
            )
        )
        return redirect('core:user_list')


class UserRejectView(OwnerRequiredMixin, View):
    """Reject a family member access request (owner only)."""

    def post(self, request, pk):
        family_member = get_object_or_404(User, pk=pk, role=Role.FAMILY_MEMBER)
        family_member.reject(by_user=request.user)
        messages.warning(
            request,
            _('Access rejected for "{name}".').format(
                name=family_member.get_full_name() or family_member.username
            )
        )
        return redirect('core:user_list')


# ========================================
# Profile Views (Self-service for all users)
# ========================================

@login_required
def profile(request):
    """User profile view - shows own info and permissions."""
    context = {
        'user': request.user,
        'permissions': request.user.get_permissions_summary(),
    }
    return render(request, 'core/profile.html', context)


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    """Update own profile (self-service)."""

    model = User
    form_class = UserChangeForm
    template_name = 'core/profile_form.html'
    success_url = reverse_lazy('core:profile')

    def get_object(self):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, _('Your profile has been updated.'))
        return super().form_valid(form)


class PasswordChangeView(LoginRequiredMixin, View):
    """Change own password."""

    template_name = 'core/password_change.html'
    form_class = PasswordChangeForm

    def get(self, request):
        form = self.form_class(user=request.user)
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        form = self.form_class(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # Keep user logged in
            messages.success(request, _('Your password has been changed successfully.'))
            return redirect('core:profile')
        return render(request, self.template_name, {'form': form})


# ========================================
# Initial Setup View (Create first owner)
# ========================================

class OwnerSetupView(View):
    """Create the initial owner account (only if no owner exists)."""

    template_name = 'core/owner_setup.html'
    form_class = OwnerCreationForm

    def dispatch(self, request, *args, **kwargs):
        # Redirect if owner already exists
        if User.objects.filter(role=Role.OWNER).exists():
            messages.info(request, _('Owner account already exists. Please log in.'))
            return redirect('login')
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        form = self.form_class()
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        form = self.form_class(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='apps.core.backends.EmailOrUsernameModelBackend')
            messages.success(request, _('Owner account created successfully! Welcome to Rental CRM.'))
            return redirect('dashboard')
        return render(request, self.template_name, {'form': form})