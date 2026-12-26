"""
LAN (Local Wi-Fi Network) settings for Rental CRM.

Used when sharing the application with family members on a private home Wi-Fi network.

Key Security Invariants:
1. DEBUG = False (no stack traces, secret keys, or debug toolbar leaked to LAN devices).
2. ALLOWED_HOSTS dynamically configurable via environment variables (ALLOWED_HOSTS / LAN_HOST).
3. CSRF_TRUSTED_ORIGINS automatically configured for local IP port 8000 so family can submit forms.
4. Secure session cookies (HttpOnly, SameSite=Lax, Session expire on browser close).
5. WhiteNoise serves static assets efficiently without requiring external web servers.
6. SQLite database file (db.sqlite3) stays local on the host machine and is never exposed directly to family devices.
"""
import os
import socket

from .base import *

# In LAN mode, DEBUG must ALWAYS be False to prevent data/code leakage
DEBUG = False

# Function to detect local LAN IP
def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'

# ALLOWED_HOSTS configuration
# Read comma-separated ALLOWED_HOSTS from environment variable
env_allowed = os.getenv('ALLOWED_HOSTS', '')
parsed_hosts = [h.strip() for h in env_allowed.split(',') if h.strip()]

# Safe default hosts
default_hosts = ['localhost', '127.0.0.1', 'testserver']

# Include detected local IP or explicit LAN_HOST
detected_ip = os.getenv('LAN_HOST', '').strip() or get_local_ip()
if detected_ip and detected_ip not in default_hosts:
    default_hosts.append(detected_ip)

# Merge environment hosts and defaults without duplicates
ALLOWED_HOSTS = list(dict.fromkeys(default_hosts + parsed_hosts))

# CSRF Trusted Origins for LAN HTTP access
# Django 4+ checks the Origin header on POST requests when DEBUG=False
env_csrf = os.getenv('CSRF_TRUSTED_ORIGINS', '')
if env_csrf:
    CSRF_TRUSTED_ORIGINS = [orig.strip() for orig in env_csrf.split(',') if orig.strip()]
else:
    CSRF_TRUSTED_ORIGINS = []
    for host in ALLOWED_HOSTS:
        if host and host != '*':
            CSRF_TRUSTED_ORIGINS.append(f"http://{host}:8000")
            CSRF_TRUSTED_ORIGINS.append(f"http://{host}")

# Session and Cookie Security
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = False  # Must be False for HTTP over local Wi-Fi
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 43200  # 12 hours
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = False  # Must be False for HTTP over local Wi-Fi
CSRF_COOKIE_SAMESITE = 'Lax'

# WhiteNoise serves static files efficiently when DEBUG=False
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Browser security headers
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True

# Logging for LAN mode
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.db.backends': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
    },
}
