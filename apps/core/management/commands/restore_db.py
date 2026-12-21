"""
Management command to restore PostgreSQL database from a backup file.
"""
import os
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Restore the PostgreSQL database from a .sql backup file.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            type=str,
            required=True,
            help='Path to the .sql backup file to restore'
        )
        parser.add_argument(
            '--noinput',
            action='store_true',
            help='Do not prompt for confirmation before restoring'
        )

    def handle(self, *args, **options):
        file_path = options['file']
        if not os.path.exists(file_path):
            raise CommandError(f"Backup file not found at: {file_path}")

        db_settings = settings.DATABASES['default']
        db_name = db_settings.get('NAME', 'rental_crm')
        db_user = db_settings.get('USER', 'rental_user')
        db_host = db_settings.get('HOST', 'localhost')
        db_port = str(db_settings.get('PORT', '5432'))
        db_pass = db_settings.get('PASSWORD', 'rental_password')

        if not options['noinput']:
            self.stdout.write(self.style.WARNING(
                f"WARNING: This will overwrite data in database '{db_name}' with contents from:\n"
                f" -> {file_path}\n"
            ))
            confirm = input("Are you sure you want to proceed with database restore? (yes/no): ")
            if confirm.lower() not in ('yes', 'y'):
                self.stdout.write(self.style.NOTICE("Restore cancelled by user."))
                return

        self.stdout.write(self.style.MIGRATE_HEADING("Restoring PostgreSQL database..."))
        success = False

        # Attempt 1: Via Docker container
        docker_cmd = [
            'docker', 'exec', '-i', 'rental_crm_postgres',
            'psql', '-U', db_user, '-d', db_name
        ]
        try:
            with open(file_path, 'rb') as f:
                subprocess.run(docker_cmd, stdin=f, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            success = True
            self.stdout.write(self.style.SUCCESS("[OK] Restored via Docker container 'rental_crm_postgres'."))
        except Exception as docker_err:
            self.stdout.write(self.style.WARNING(f"Docker psql restore attempt: {docker_err}. Trying host psql CLI..."))

        # Attempt 2: Via host psql CLI
        if not success:
            env = os.environ.copy()
            env['PGPASSWORD'] = db_pass
            host_cmd = [
                'psql',
                '-h', db_host,
                '-p', db_port,
                '-U', db_user,
                '-d', db_name
            ]
            try:
                with open(file_path, 'rb') as f:
                    subprocess.run(host_cmd, stdin=f, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, env=env)
                success = True
                self.stdout.write(self.style.SUCCESS("[OK] Restored via host psql CLI."))
            except Exception as host_err:
                raise CommandError(f"Database restore failed: {host_err}")

        if success:
            self.stdout.write(self.style.SUCCESS(f"[SUCCESS] Database '{db_name}' restored successfully from:\n -> {file_path}"))
