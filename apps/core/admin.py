"""
Admin configuration for core app.

Customizes Django admin for User model with role-based display.
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .forms import OwnerCreationForm, UserAdminChangeForm
from .models import Role, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom admin for User model."""

    form = UserAdminChangeForm
    add_form = OwnerCreationForm

    # List display
    list_display = (
        'username', 'email', 'get_full_name', 'role',
        'is_active', 'is_staff', 'created_by', 'date_joined'
    )
    list_filter = ('role', 'is_active', 'is_staff', 'is_superuser', 'created_by')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'phone')
    ordering = ('-date_joined',)
    readonly_fields = ('last_login', 'date_joined', 'created_by', 'created_at', 'updated_at')

    # Fieldsets for change form
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        (_('Personal info'), {'fields': ('first_name', 'last_name', 'email', 'phone')}),
        (_('Role & Permissions'), {'fields': ('role', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        (_('Relationships'), {'fields': ('created_by',)}),
        (_('Important dates'), {'fields': ('last_login', 'date_joined', 'created_at', 'updated_at')}),
    )

    # Fieldsets for add form
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'first_name', 'last_name', 'password1', 'password2'),
        }),
    )

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_owner and not request.user.is_superuser:
            # Owners can only see their created family members and themselves
            return qs.filter(
                models.Q(pk=request.user.pk) |
                models.Q(created_by=request.user)
            )
        return qs

    def get_readonly_fields(self, request, obj=None):
        readonly = list(self.readonly_fields)
        if obj:
            # Prevent changing role in admin
            readonly.append('role')
            # Prevent changing own permissions
            if obj == request.user:
                readonly.extend(['is_staff', 'is_superuser', 'is_active'])
        return readonly

    def has_add_permission(self, request):
        # Only allow adding if no owner exists (initial setup)
        # or if superuser
        if request.user.is_superuser:
            return True
        return not User.objects.filter(role=Role.OWNER).exists()

    def has_delete_permission(self, request, obj=None):
        # Prevent deleting owner account
        if obj and obj.is_owner:
            return False
        return super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            # New user - set created_by
            obj.created_by = request.user
            # Only superusers can create owners
            if not request.user.is_superuser:
                obj.role = Role.FAMILY_MEMBER
                obj.is_staff = False
                obj.is_superuser = False
        super().save_model(request, obj, form, change)


# Import models for the get_queryset method
from django.db import models