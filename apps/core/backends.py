"""
Authentication backends for Rental CRM.

Supports authenticating users by either Email or Username.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameModelBackend(ModelBackend):
    """
    Authenticate against User model using either email or username.
    Performs case-insensitive matching and whitespace stripping.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get('email') or kwargs.get('username')

        if not username or not password:
            return None

        username = str(username).strip()
        UserModel = get_user_model()

        try:
            # Case-insensitive match on either email or username
            user = UserModel.objects.filter(
                Q(email__iexact=username) | Q(username__iexact=username)
            ).first()
        except (UserModel.DoesNotExist, ValueError, TypeError):
            return None

        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
