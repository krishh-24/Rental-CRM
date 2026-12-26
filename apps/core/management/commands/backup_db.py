"""
Management command to create a timestamped SQLite database backup.

Uses Python's built-in sqlite3 online backup API so backups are consistent
even while the Django server is running. Stores backups in `backups/` and
retains the most recent N files (default: 30).
"""
import datetime
import os
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Create a timestamped backup of the SQLite database.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--output-dir',
            type=str,
            default='',
            help='Directory to store the backup file (default: <BASE_DIR>/backups)'
        )
        parser.add_argument(
            '--retain',
            type=int,
            default=30,
            help='Number of recent backups to retain (default: 30)'
        )

    def handle(self, *args, **options):
        db_settings = settings.DATABASES['default']
        db_path = str(db_settings.get('NAME', ''))
        if not db_path or not os.path.exists(db_path):
            raise CommandError(f"SQLite database file not found at: {db_path}")

        base_dir = str(settings.BASE_DIR)
        backup_dir = options['output_dir'] or os.path.join(base_dir, 'backups')
        os.makedirs(backup_dir, exist_ok=True)

        now_str = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_filename = f"rental_crm_backup_{now_str}.sqlite3"
        backup_path = os.path.join(backup_dir, backup_filename)

        self.stdout.write(self.style.MIGRATE_HEADING(f"Starting SQLite backup for '{db_path}'..."))

        try:
            with sqlite3.connect(db_path) as source_conn:
                with sqlite3.connect(backup_path) as backup_conn:
                    source_conn.backup(backup_conn)
        except Exception as err:
            if os.path.exists(backup_path):
                os.remove(backup_path)
            raise CommandError(f"Backup failed: {err}")

        file_size_kb = round(os.path.getsize(backup_path) / 1024, 2)
        self.stdout.write(self.style.SUCCESS(
            f"[SUCCESS] Database backup saved to:\n -> {backup_path} ({file_size_kb} KB)"
        ))

        retain_count = options['retain']
        all_backups = sorted(
            [
                os.path.join(backup_dir, f)
                for f in os.listdir(backup_dir)
                if f.startswith('rental_crm_backup_') and f.endswith('.sqlite3')
            ],
            key=os.path.getmtime
        )
        if len(all_backups) > retain_count:
            for old_file in all_backups[:-retain_count]:
                try:
                    os.remove(old_file)
                    self.stdout.write(self.style.WARNING(f"Removed older rotated backup: {os.path.basename(old_file)}"))
                except OSError:
                    pass
