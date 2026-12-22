"""
Middleware enforcing owner approval for family member accounts.
"""
from django.shortcuts import redirect
from django.urls import reverse


class ApprovalRequiredMiddleware:
    """
    Redirect authenticated but unapproved (pending or rejected) users
    to the access status page on every protected route.
    Owners are always considered approved.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user and user.is_authenticated and not user.is_approved:
            allowed_paths = {
                reverse('core:access_status'),
                reverse('logout'),
                reverse('core:logout'),
                reverse('login'),
                reverse('core:login'),
                reverse('register'),
                reverse('core:register'),
            }
            if request.path not in allowed_paths and not request.path.startswith('/static/'):
                return redirect('core:access_status')

        return self.get_response(request)
