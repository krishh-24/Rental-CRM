"""
Management command to restore the SQLite database from a backup file.
"""
import os
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Restore the SQLite database from a .sqlite3 backup file.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            type=str,
            required=True,
            help='Path to the .sqlite3 backup file to restore'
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
        db_path = str(db_settings.get('NAME', ''))

        if not options['noinput']:
            self.stdout.write(self.style.WARNING(
                f"WARNING: This will overwrite data in database '{db_path}' with contents from:\n"
                f" -> {file_path}\n"
            ))
            confirm = input("Are you sure you want to proceed with database restore? (yes/no): ")
            if confirm.lower() not in ('yes', 'y'):
                self.stdout.write(self.style.NOTICE("Restore cancelled by user."))
                return

        self.stdout.write(self.style.MIGRATE_HEADING("Restoring SQLite database..."))
        try:
            with sqlite3.connect(file_path) as source_conn:
                with sqlite3.connect(db_path) as dest_conn:
                    source_conn.backup(dest_conn)
        except Exception as err:
            raise CommandError(f"Database restore failed: {err}")

        self.stdout.write(self.style.SUCCESS(f"[SUCCESS] Database '{db_path}' restored successfully from:\n -> {file_path}"))
