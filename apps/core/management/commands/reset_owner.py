from django.core.management.base import BaseCommand

from apps.core.models import Role, User


class Command(BaseCommand):
    help = 'Clears existing mock owner and users so you can run initial setup, or creates a new owner.'

    def add_arguments(self, parser):
        parser.add_argument('--clear-all', action='store_true', help='Remove all mock/test users and owners.')
        parser.add_argument('--username', type=str, help='New owner username')
        parser.add_argument('--email', type=str, help='New owner email')
        parser.add_argument('--password', type=str, help='New owner password')

    def handle(self, *args, **options):
        if options['username'] and options['email'] and options['password']:
            # Remove any existing owner first
            User.objects.filter(role=Role.OWNER).delete()
            owner = User.objects.create_owner(
                username=options['username'],
                email=options['email'],
                password=options['password']
            )
            self.stdout.write(self.style.SUCCESS(f"Successfully created owner: {owner.username} ({owner.email})"))
            return

        if options['clear_all']:
            count = User.objects.all().count()
            User.objects.all().delete()
            self.stdout.write(self.style.SUCCESS(f"Successfully removed {count} users. Initial setup (/accounts/setup/) is now active!"))
            return

        # Default action: remove any existing owner
        owners = User.objects.filter(role=Role.OWNER)
        count = owners.count()
        owners.delete()
        self.stdout.write(self.style.SUCCESS(f"Removed {count} owner account(s). You can now register via /accounts/setup/."))
