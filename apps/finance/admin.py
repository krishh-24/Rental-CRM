from django.contrib import admin

from .models import FinancialTransaction, OpeningBalance


@admin.register(FinancialTransaction)
class FinancialTransactionAdmin(admin.ModelAdmin):
    list_display = (
        'transaction_date',
        'transaction_type',
        'category',
        'amount',
        'shop',
        'source_reference',
        'payment_method',
        'is_void',
        'created_by',
        'created_at',
    )
    list_filter = ('transaction_type', 'category', 'payment_method', 'is_void', 'transaction_date')
    search_fields = ('description', 'reference_number', 'source_reference', 'shop__name_or_number')
    readonly_fields = ('rent_payment', 'idempotency_key', 'created_by', 'created_at', 'updated_at', 'voided_at', 'voided_by')

    def has_delete_permission(self, request, obj=None):
        """Enforce financial rule: never permanently delete posted transactions."""
        return False


@admin.register(OpeningBalance)
class OpeningBalanceAdmin(admin.ModelAdmin):
    list_display = ('as_of_date', 'amount', 'notes', 'created_by', 'created_at', 'updated_at')
    ordering = ('-as_of_date', '-created_at')

