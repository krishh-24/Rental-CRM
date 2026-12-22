"""
URL configuration for Rental CRM project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core.views import (
    LoginView,
    LogoutView,
    RegisterView,
    dashboard,
    protected_media_serve,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', dashboard, name='dashboard'),
    path('accounts/', include('apps.core.urls')),
    path('rentals/', include('apps.rentals.urls')),
    path('finance/', include('apps.finance.urls')),
    # Direct auth URLs
    path('login/', LoginView.as_view(), name='login'),
    path('register/', RegisterView.as_view(), name='register'),
    path('logout/', LogoutView.as_view(), name='logout'),
    # Secure protected media serving (requires authentication)
    path('media/<path:path>', protected_media_serve, name='protected_media'),
]

# Serve static files in development (WhiteNoise handles static in production/LAN)
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
