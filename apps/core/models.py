"""
Core models for Rental CRM.

Custom User model with role-based access control:
- Owner: Full access to all features
- Family Member: Limited access to business records
"""
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.translation import gettext_lazy as _


class Role(models.TextChoices):
    """User roles for the rental management system."""
    OWNER = 'owner', _('Owner')
    FAMILY_MEMBER = 'family_member', _('Family Member')


class UserManager(BaseUserManager):
    """Custom manager for User model."""

    def create_user(self, username, email, password, **extra_fields):
        """Create and save a regular user."""
        if not email:
            raise ValueError(_('The Email field must be set'))
        email = self.normalize_email(email)
        username = self.model.normalize_username(username)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password, **extra_fields):
        """Create and save a superuser."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', Role.OWNER)

        if extra_fields.get('is_staff') is not True:
            raise ValueError(_('Superuser must have is_staff=True.'))
        if extra_fields.get('is_superuser') is not True:
            raise ValueError(_('Superuser must have is_superuser=True.'))

        return self.create_user(username, email, password, **extra_fields)

    def create_owner(self, username, email, password, **extra_fields):
        """Create an owner user."""
        extra_fields.setdefault('role', Role.OWNER)
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(username, email, password, **extra_fields)

    def create_family_member(self, username, email, password, **extra_fields):
        """Create a family member user."""
        extra_fields.setdefault('role', Role.FAMILY_MEMBER)
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self.create_user(username, email, password, **extra_fields)


class User(AbstractUser):
    """
    Custom User model for Rental CRM.

    Extends AbstractUser to add role-based permissions.
    Uses email as the unique identifier for authentication.
    """

    email = models.EmailField(_('email address'), unique=True)

    role = models.CharField(
        _('role'),
        max_length=20,
        choices=Role.choices,
        default=Role.FAMILY_MEMBER,
        help_text=_('User role determines access level.'),
    )

    phone = models.CharField(
        _('phone number'),
        max_length=20,
        blank=True,
        help_text=_('Contact phone number.'),
    )

    is_active = models.BooleanField(
        _('active'),
        default=True,
        help_text=_(
            'Designates whether this user should be treated as active. '
            'Unselect this instead of deleting accounts.'
        ),
    )

    created_by = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_users',
        verbose_name=_('created by'),
        help_text=_('The user who created this account (for family members).'),
    )

    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    class Meta:
        verbose_name = _('user')
        verbose_name_plural = _('users')
        ordering = ['-date_joined']
        permissions = [
            ('can_manage_users', 'Can manage family member accounts'),
            ('view_financial_reports', 'Can view financial reports'),
            ('manage_properties', 'Can manage properties/shops'),
            ('manage_tenants', 'Can manage tenants'),
        ]

    def __str__(self):
        return f'{self.get_full_name() or self.username} ({self.get_role_display()})'

    def save(self, *args, **kwargs):
        # Ensure only one owner exists (enforced at application level)
        if self.role == Role.OWNER and not self.pk:
            existing_owner = User.objects.filter(role=Role.OWNER).first()
            if existing_owner:
                raise ValueError(_('An owner account already exists. Only one owner is allowed.'))
        super().save(*args, **kwargs)

    @property
    def is_owner(self):
        """Check if user is an owner."""
        return self.role == Role.OWNER

    @property
    def is_family_member(self):
        """Check if user is a family member."""
        return self.role == Role.FAMILY_MEMBER

    def can_create_users(self):
        """Check if user can create family member accounts."""
        return self.is_owner

    def can_change_own_role(self):
        """Family members cannot change their own role."""
        return False

    def get_permissions_summary(self):
        """Return a summary of user permissions based on role."""
        if self.is_owner:
            return {
                'can_manage_users': True,
                'can_view_financial_reports': True,
                'can_manage_properties': True,
                'can_manage_tenants': True,
                'can_manage_finance': True,
                'is_admin': True,
            }
        return {
            'can_manage_users': False,
            'can_view_financial_reports': True,
            'can_manage_properties': True,
            'can_manage_tenants': True,
            'can_manage_finance': True,
            'is_admin': False,
        }