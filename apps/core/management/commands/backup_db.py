"""
Management command to create a timestamped PostgreSQL database backup.

Supports:
1. Docker container execution: `docker exec rental_crm_postgres pg_dump ...`
2. Local host `pg_dump` CLI fallback.
3. Timestamped SQL output in `backups/` directory.
4. Retention policy to keep the last N backups (default: 30).
"""
import datetime
import os
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Create a timestamped backup of the PostgreSQL database.'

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
        base_dir = str(settings.BASE_DIR)
        backup_dir = options['output_dir'] or os.path.join(base_dir, 'backups')
        os.makedirs(backup_dir, exist_ok=True)

        now_str = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_filename = f"rental_crm_backup_{now_str}.sql"
        backup_path = os.path.join(backup_dir, backup_filename)

        db_settings = settings.DATABASES['default']
        db_name = db_settings.get('NAME', 'rental_crm')
        db_user = db_settings.get('USER', 'rental_user')
        db_host = db_settings.get('HOST', 'localhost')
        db_port = str(db_settings.get('PORT', '5432'))
        db_pass = db_settings.get('PASSWORD', 'rental_password')

        self.stdout.write(self.style.MIGRATE_HEADING(f"Starting PostgreSQL backup for database '{db_name}'..."))

        success = False

        # Attempt 1: Execute pg_dump via running Docker container
        docker_cmd = [
            'docker', 'exec', 'rental_crm_postgres',
            'pg_dump', '-U', db_user, '-d', db_name, '--clean', '--if-exists'
        ]
        try:
            with open(backup_path, 'wb') as f:
                subprocess.run(docker_cmd, stdout=f, stderr=subprocess.PIPE, check=True)
            success = True
            self.stdout.write(self.style.SUCCESS("[OK] Dump created via Docker container 'rental_crm_postgres'."))
        except (subprocess.CalledProcessError, FileNotFoundError, OSError) as docker_err:
            self.stdout.write(self.style.WARNING(f"Docker pg_dump attempt: {docker_err}. Trying host pg_dump CLI..."))

        # Attempt 2: Execute host pg_dump CLI if Docker direct command didn't succeed
        if not success:
            env = os.environ.copy()
            env['PGPASSWORD'] = db_pass
            host_cmd = [
                'pg_dump',
                '-h', db_host,
                '-p', db_port,
                '-U', db_user,
                '-d', db_name,
                '--clean',
                '--if-exists'
            ]
            try:
                with open(backup_path, 'wb') as f:
                    subprocess.run(host_cmd, stdout=f, stderr=subprocess.PIPE, check=True, env=env)
                success = True
                self.stdout.write(self.style.SUCCESS("[OK] Dump created via host pg_dump CLI."))
            except Exception as host_err:
                if os.path.exists(backup_path):
                    os.remove(backup_path)
                self.stderr.write(self.style.ERROR(f"[FAIL] Backup failed: {host_err}"))
                return

        if success and os.path.exists(backup_path):
            file_size_kb = round(os.path.getsize(backup_path) / 1024, 2)
            self.stdout.write(self.style.SUCCESS(
                f"[SUCCESS] Database backup saved to:\n -> {backup_path} ({file_size_kb} KB)"
            ))

            # Retention cleanup
            retain_count = options['retain']
            all_backups = sorted(
                [os.path.join(backup_dir, f) for f in os.listdir(backup_dir) if f.startswith('rental_crm_backup_') and f.endswith('.sql')],
                key=os.path.getmtime
            )
            if len(all_backups) > retain_count:
                to_delete = all_backups[:-retain_count]
                for old_file in to_delete:
                    try:
                        os.remove(old_file)
                        self.stdout.write(self.style.WARNING(f"Removed older rotated backup: {os.path.basename(old_file)}"))
                    except Exception:
                        pass
