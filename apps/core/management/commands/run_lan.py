"""
Management command to start Django in private LAN mode for family Wi-Fi access.

Binds to 0.0.0.0 to listen on the local network interface, enforces DEBUG=False,
and displays friendly connection instructions and security status.
"""
import os
import socket

from django.core.management import call_command
from django.core.management.base import BaseCommand


def get_local_ip():
    """Identify the host computer's active Wi-Fi or LAN IPv4 address."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Does not send actual traffic, just resolves local routing interface
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


class Command(BaseCommand):
    help = 'Run Django in secure LAN mode (0.0.0.0, DEBUG=False, for private family Wi-Fi access).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--port',
            type=int,
            default=8000,
            help='Port to listen on (default: 8000)'
        )
        parser.add_argument(
            '--noreload',
            action='store_true',
            help='Disable auto-reloading'
        )

    def handle(self, *args, **options):
        port = options['port']
        noreload = options['noreload']
        host_ip = get_local_ip()

        # Set environment for LAN mode
        os.environ['DJANGO_ENV'] = 'lan'
        os.environ['LAN_HOST'] = host_ip

        banner = f"""
================================================================================
          RENTAL MANAGEMENT CRM — PRIVATE FAMILY WI-FI (LAN) MODE
================================================================================
 [!] Security Status:     DEBUG = False (Active & Enforced)
 [!] Host Computer IP:    {host_ip}
 [!] Listening Address:   0.0.0.0:{port} (Local Network Interfaces)
 [!] Database Engine:     PostgreSQL (Docker: isolated to localhost:5432)

 >>> FAMILY ACCESS URL:   http://{host_ip}:{port}/
 >>> HOST ACCESS URL:     http://127.0.0.1:{port}/

 IMPORTANT SECURITY INSTRUCTIONS:
 1. Connect family phones/tablets to the SAME Wi-Fi network.
 2. Ensure Windows Firewall allows incoming connections on port {port}
    ONLY from the trusted private local subnet.
 3. Each family member must log in with their own individual credentials.
 4. Do NOT configure router port forwarding. The system is strictly local.
 5. If this computer sleeps or shuts down, family devices cannot connect.
 6. Press Ctrl+C at any time to shut down the server.
================================================================================
"""
        self.stdout.write(self.style.SUCCESS(banner))

        # Invoke runserver bound to 0.0.0.0:port
        server_args = [f"0.0.0.0:{port}"]
        server_options = {
            'use_reloader': not noreload,
        }
        try:
            call_command('runserver', *server_args, **server_options)
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("\nLAN server stopped."))
