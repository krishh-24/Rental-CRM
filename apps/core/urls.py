"""
URL configuration for core app.

Authentication and user management URLs.
"""
from django.urls import path

from . import views

app_name = 'core'

urlpatterns = [
    # Authentication
    path('login/', views.LoginView.as_view(), name='login'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('access-status/', views.AccessStatusView.as_view(), name='access_status'),
    path('logout/', views.LogoutView.as_view(), name='logout'),

    # Dashboard
    path('dashboard/', views.dashboard, name='dashboard'),

    # Initial owner setup (only if no owner exists)
    path('setup/', views.OwnerSetupView.as_view(), name='owner_setup'),

    # Profile (self-service)
    path('profile/', views.profile, name='profile'),
    path('profile/edit/', views.ProfileUpdateView.as_view(), name='profile_edit'),
    path('profile/password/', views.PasswordChangeView.as_view(), name='password_change'),

    # User Management (Owner only)
    path('users/', views.UserListView.as_view(), name='user_list'),
    path('users/add/', views.UserCreateView.as_view(), name='user_create'),
    path('users/<int:pk>/', views.UserDetailView.as_view(), name='user_detail'),
    path('users/<int:pk>/edit/', views.UserUpdateView.as_view(), name='user_update'),
    path('users/<int:pk>/toggle/', views.UserToggleActiveView.as_view(), name='user_toggle_active'),
    path('users/<int:pk>/approve/', views.UserApproveView.as_view(), name='user_approve'),
    path('users/<int:pk>/reject/', views.UserRejectView.as_view(), name='user_reject'),
]