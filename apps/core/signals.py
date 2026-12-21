"""
Signals for core app.

Handle user-related signals like creating profiles, logging, etc.
"""
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Role, User


@receiver(pre_save, sender=User)
def user_pre_save(sender, instance, **kwargs):
    """Pre-save signal for User model."""
    # Ensure email is lowercase
    if instance.email:
        instance.email = instance.email.lower()

    # Ensure username is lowercase
    if instance.username:
        instance.username = instance.username.lower()

    # Validate only one owner exists
    if instance.role == Role.OWNER:
        existing_owner = User.objects.filter(role=Role.OWNER).exclude(pk=instance.pk).first()
        if existing_owner:
            raise ValueError('An owner account already exists. Only one owner is allowed.')


@receiver(post_save, sender=User)
def user_post_save(sender, instance, created, **kwargs):
    """Post-save signal for User model."""
    if created:
        # Log user creation
        if instance.created_by:
            print(f'User {instance.username} created by {instance.created_by.username}')
        else:
            print(f'Initial owner account created: {instance.username}')