"""
Settings package for Rental CRM.

Usage:
    Development:   python manage.py runserver --settings=config.settings.development
    Production:    python manage.py runserver --settings=config.settings.production

Or set DJANGO_SETTINGS_MODULE environment variable:
    export DJANGO_SETTINGS_MODULE=config.settings.development
"""
import os

# Default to development settings
ENV = os.getenv('DJANGO_ENV', 'development')

if ENV == 'production':
    from .production import *
elif ENV == 'lan':
    from .lan import *
else:
    from .development import *
