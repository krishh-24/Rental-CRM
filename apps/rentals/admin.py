"""
Django Admin configuration for Rentals models.
"""
from django.contrib import admin

from .models import Lease, Shop, Tenant


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ('name_or_number', 'rental_status', 'monthly_rent', 'current_tenant', 'created_at')
    list_filter = ('rental_status',)
    search_fields = ('name_or_number', 'description', 'address')
    readonly_fields = ('rental_status', 'created_at', 'updated_at')


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone', 'email', 'is_archived', 'current_shop', 'created_at')
    list_filter = ('is_archived',)
    search_fields = ('full_name', 'phone', 'email', 'identification_details')
    readonly_fields = ('created_at', 'updated_at', 'archived_at')


@admin.register(Lease)
class LeaseAdmin(admin.ModelAdmin):
    list_display = ('shop', 'tenant', 'monthly_rent', 'start_date', 'end_date', 'status', 'created_at')
    list_filter = ('status', 'start_date', 'rent_due_day')
    search_fields = ('shop__name_or_number', 'tenant__full_name')
    readonly_fields = ('created_at', 'updated_at')
