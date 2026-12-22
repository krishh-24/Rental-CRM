"""
Forms for Rental CRM core app.

Authentication and user management forms with Bootstrap 5 styling.
"""
from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import (
    AuthenticationForm as BaseAuthenticationForm,
)
from django.contrib.auth.forms import (
    PasswordChangeForm as BasePasswordChangeForm,
)
from django.contrib.auth.forms import (
    UserChangeForm as BaseUserChangeForm,
)
from django.contrib.auth.forms import (
    UserCreationForm as BaseUserCreationForm,
)
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import ApprovalStatus, Role, User


class BootstrapFormMixin:
    """Mixin to add Bootstrap 5 classes to form fields."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            # Skip hidden fields
            if isinstance(field.widget, forms.HiddenInput):
                continue

            # Add form-control class to all inputs
            existing_classes = field.widget.attrs.get('class', '')
            if 'form-control' not in existing_classes:
                field.widget.attrs['class'] = f'{existing_classes} form-control'.strip()

            # Add placeholder from label if not set
            if not field.widget.attrs.get('placeholder') and field.label:
                field.widget.attrs['placeholder'] = field.label

            # Add aria-describedby for help text
            if field.help_text:
                help_text_id = f'{field_name}-help'
                field.widget.attrs['aria-describedby'] = help_text_id


class AuthenticationForm(BootstrapFormMixin, BaseAuthenticationForm):
    """Custom login form supporting either email or username."""

    username = forms.CharField(
        label=_('Email or Username'),
        widget=forms.TextInput(attrs={
            'autofocus': True,
            'autocomplete': 'username',
        }),
    )

    password = forms.CharField(
        label=_('Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'current-password',
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'class': 'form-control form-control-lg',
            'placeholder': _('Enter your email or username'),
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control form-control-lg',
            'placeholder': _('Enter your password'),
        })

    def clean(self):
        """Authenticate user by either email or username."""
        username = (self.cleaned_data.get('username') or '').strip()
        password = self.cleaned_data.get('password')

        if username and password:
            self.user_cache = authenticate(
                self.request, username=username, password=password
            )
            if self.user_cache is None:
                raise forms.ValidationError(
                    _('Invalid email/username or password. Please try again.'),
                    code='invalid_login',
                )
            else:
                self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class UserCreationForm(BootstrapFormMixin, forms.ModelForm):
    """Form for creating new family member accounts (owner only).

    Does not include password fields - a random password is generated
    and the user can change it on first login.
    """

    email = forms.EmailField(
        label=_('Email'),
        required=True,
        widget=forms.EmailInput(attrs={
            'autocomplete': 'email',
        }),
    )

    first_name = forms.CharField(
        label=_('First Name'),
        max_length=150,
        required=True,
    )

    last_name = forms.CharField(
        label=_('Last Name'),
        max_length=150,
        required=True,
    )

    phone = forms.CharField(
        label=_('Phone Number'),
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': _('Optional'),
        }),
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name', 'phone')

    def __init__(self, *args, **kwargs):
        self.request_user = kwargs.pop('request_user', None)
        super().__init__(*args, **kwargs)

        # Only owners can create users, and they can only create family members
        if self.request_user and not self.request_user.is_owner:
            raise PermissionError(_('Only owners can create user accounts.'))

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_('A user with this email already exists.'))
        return email

    def clean_username(self):
        username = self.cleaned_data['username'].lower()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_('A user with this username already exists.'))
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = Role.FAMILY_MEMBER
        user.created_by = self.request_user
        user.approval_status = ApprovalStatus.APPROVED
        user.approved_by = self.request_user
        user.approved_at = timezone.now()
        user.is_staff = False
        user.is_superuser = False
        # Generate a random password
        import secrets
        import string
        alphabet = string.ascii_letters + string.digits
        password = ''.join(secrets.choice(alphabet) for _ in range(12))
        user.set_password(password)
        if commit:
            user.save()
        return user


class FamilyMemberRegistrationForm(BootstrapFormMixin, BaseUserCreationForm):
    """Public self-registration form for family members requesting access."""

    email = forms.EmailField(
        label=_('Email'),
        required=True,
        widget=forms.EmailInput(attrs={'autocomplete': 'email'}),
    )

    first_name = forms.CharField(
        label=_('First Name'),
        max_length=150,
        required=True,
    )

    last_name = forms.CharField(
        label=_('Last Name'),
        max_length=150,
        required=True,
    )

    phone = forms.CharField(
        label=_('Phone Number'),
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': _('Optional')}),
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name', 'phone')

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email

    def clean_username(self):
        username = self.cleaned_data['username'].lower()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_('An account with this username already exists.'))
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = Role.FAMILY_MEMBER
        user.approval_status = ApprovalStatus.PENDING
        user.is_staff = False
        user.is_superuser = False
        user.is_active = True
        if commit:
            user.save()
        return user


class UserChangeForm(BootstrapFormMixin, BaseUserChangeForm):
    """Form for updating user profile (self-service)."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'phone')
        widgets = {
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove password field from change form (use separate password change form)
        if 'password' in self.fields:
            del self.fields['password']

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        # Check uniqueness excluding current user
        if User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_('A user with this email already exists.'))
        return email


class UserAdminChangeForm(BootstrapFormMixin, BaseUserChangeForm):
    """Form for owner to manage family member accounts."""

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'phone', 'is_active')
        widgets = {
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove password field
        if 'password' in self.fields:
            del self.fields['password']

        # Family members cannot be made owners or given staff/superuser status
        self.fields['username'].disabled = True  # Username cannot be changed

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_('A user with this email already exists.'))
        return email


class PasswordChangeForm(BootstrapFormMixin, BasePasswordChangeForm):
    """Custom password change form with Bootstrap styling."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs.update({
                'class': 'form-control form-control-lg',
                'autocomplete': 'new-password' if 'new' in field_name else 'current-password',
            })


class OwnerCreationForm(BootstrapFormMixin, BaseUserCreationForm):
    """Form for creating the initial owner account (used during setup)."""

    email = forms.EmailField(
        label=_('Email'),
        required=True,
    )

    first_name = forms.CharField(
        label=_('First Name'),
        max_length=150,
        required=True,
    )

    last_name = forms.CharField(
        label=_('Last Name'),
        max_length=150,
        required=True,
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Check if owner already exists
        if User.objects.filter(role=Role.OWNER).exists():
            raise ValueError(_('An owner account already exists.'))

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_('A user with this email already exists.'))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = Role.OWNER
        user.is_staff = True
        user.is_superuser = True
        if commit:
            user.save()
        return user