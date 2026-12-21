"""
URL configuration for Rentals app (Shops, Tenants, Leases).
"""
from django.urls import path

from . import views

app_name = 'rentals'

urlpatterns = [
    # Shops
    path('shops/', views.ShopListView.as_view(), name='shop_list'),
    path('shops/add/', views.ShopCreateView.as_view(), name='shop_create'),
    path('shops/<int:pk>/', views.ShopDetailView.as_view(), name='shop_detail'),
    path('shops/<int:pk>/edit/', views.ShopUpdateView.as_view(), name='shop_update'),
    path('shops/<int:pk>/delete/', views.ShopDeleteView.as_view(), name='shop_delete'),

    # Tenants
    path('tenants/', views.TenantListView.as_view(), name='tenant_list'),
    path('tenants/add/', views.TenantCreateView.as_view(), name='tenant_create'),
    path('tenants/<int:pk>/', views.TenantDetailView.as_view(), name='tenant_detail'),
    path('tenants/<int:pk>/edit/', views.TenantUpdateView.as_view(), name='tenant_update'),
    path('tenants/<int:pk>/archive/', views.TenantArchiveToggleView.as_view(), name='tenant_archive_toggle'),

    # Leases
    path('leases/', views.LeaseListView.as_view(), name='lease_list'),
    path('leases/add/', views.LeaseCreateView.as_view(), name='lease_create'),
    path('leases/<int:pk>/', views.LeaseDetailView.as_view(), name='lease_detail'),
    path('leases/<int:pk>/edit/', views.LeaseUpdateView.as_view(), name='lease_update'),
    path('leases/<int:pk>/terminate/', views.LeaseTerminateView.as_view(), name='lease_terminate'),

    # Rent Management & Payments
    path('rent/', views.RentChargeListView.as_view(), name='rent_charge_list'),
    path('rent/<int:pk>/', views.RentChargeDetailView.as_view(), name='rent_charge_detail'),
    path('rent/<int:charge_pk>/pay/', views.RentPaymentCreateView.as_view(), name='rent_payment_create'),
    path('rent/payments/<int:pk>/void/', views.RentPaymentVoidView.as_view(), name='rent_payment_void'),
    path('rent/generate/', views.GenerateRentChargesView.as_view(), name='generate_rent_charges'),
]
