"""
URL configuration for Finance app (General Income, Security Deposits, and Expenses).
"""
from django.urls import path

from . import views

app_name = 'finance'

urlpatterns = [
    path('', views.TransactionListView.as_view(), name='transaction_list'),
    path('income/add/', views.IncomeCreateView.as_view(), name='income_create'),
    path('expense/add/', views.ExpenseCreateView.as_view(), name='expense_create'),
    path('opening-balance/', views.OpeningBalanceUpdateView.as_view(), name='opening_balance_update'),
    path('transactions/<int:pk>/', views.TransactionDetailView.as_view(), name='transaction_detail'),
    path('transactions/<int:pk>/void/', views.TransactionVoidView.as_view(), name='transaction_void'),
    path('reports/', views.ReportsIndexView.as_view(), name='reports_index'),
    path('reports/<slug:report_type>/', views.FinancialReportView.as_view(), name='financial_report'),
]
