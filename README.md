# Rental Management & Finance CRM

A private Django-based CRM for managing rental properties, tracking income, expenses, payments, and pending rent. Built for personal business use with three shops.

## 🏗️ Tech Stack

- **Backend**: Python 3.11+, Django 5.x
- **Database**: PostgreSQL 16 (via Docker)
- **Frontend**: HTML, CSS, Bootstrap 5, Chart.js
- **Environment**: Docker Compose for PostgreSQL
- **Currency**: INR (₹)
- **Timezone**: Asia/Kolkata

## 📁 Project Structure

```
rental_crm/
├── config/                 # Django project configuration
│   ├── settings/          # Settings (base, development, production)
│   ├── urls.py            # Root URL configuration
│   ├── wsgi.py            # WSGI entry point
│   └── asgi.py            # ASGI entry point
├── apps/                  # Django applications
│   └── core/              # Authentication & user management
├── static/                # Static files (CSS, JS, images)
├── media/                 # User uploaded files
├── templates/             # Base templates and partials
├── staticfiles/           # Collected static files (production)
├── docker-compose.yml     # PostgreSQL container
├── requirements.txt       # Python dependencies
├── .env                   # Environment variables (local)
├── .env.example           # Environment template
├── manage.py              # Django management script
└── README.md              # This file
```

## 🚀 Quick Start

### Prerequisites

- Python 3.11 or higher
- Docker and Docker Compose
- Git

### 1. Clone and Navigate

```bash
cd rental_crm
```

### 2. Create Virtual Environment

```bash
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Windows (Command Prompt)
python -m venv .venv
.\.venv\Scripts\activate.bat

# Linux/macOS/Git Bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure Environment

Copy the example environment file and adjust values:

```bash
# Windows (PowerShell)
Copy-Item .env.example .env

# Windows (Command Prompt)
copy .env.example .env

# Linux/macOS/Git Bash
cp .env.example .env
```

Edit `.env` with your settings:

```env
# Django Settings
SECRET_KEY=your-generated-secret-key-here
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

# Database Settings
POSTGRES_DB=rental_crm
POSTGRES_USER=rental_user
POSTGRES_PASSWORD=your-secure-password
POSTGRES_HOST=localhost
POSTGRES_PORT=5432

# Business Settings
BUSINESS_CURRENCY=INR
TIME_ZONE=Asia/Kolkata
```

**Generate a secure SECRET_KEY:**

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 5. Start PostgreSQL Database

```bash
docker-compose up -d
```

Verify it's running:

```bash
docker-compose ps
docker-compose logs postgres
```

### 6. Run Django Migrations

```bash
python manage.py migrate
```

### 7. Create Superuser (Admin) - Optional

The first user is created via the web setup page at `/setup/`. You can also create a Django admin superuser:

```bash
python manage.py createsuperuser
```

### 8. Collect Static Files (for production)

```bash
python manage.py collectstatic --noinput
```

### 9. Run Development Server

```bash
python manage.py runserver
```

Visit: http://127.0.0.1:8000/
Admin: http://127.0.0.1:8000/admin/

## 🔐 Authentication & User Management

### First-Time Setup

1. Navigate to http://127.0.0.1:8000/setup/
2. Create the **Owner** account (first and only owner)
3. Login with your credentials

### User Roles

| Role | Permissions |
|------|-------------|
| **Owner** | Full access: manage users, properties, tenants, finance, reports, Django admin |
| **Family Member** | View business records, manage properties/tenants/finance (read/write), no user management |

### Owner Capabilities

- Create family member accounts
- View/list all family members
- Edit family member details
- Activate/deactivate family member accounts
- Access Django admin panel
- Full CRUD on all future modules

### Family Member Capabilities

- View dashboard and business metrics
- Manage own profile and password
- Access business modules (properties, tenants, finance) - *when implemented*
- Cannot create users or change roles

## 🐳 Docker Commands

### Start Database

```bash
docker-compose up -d
```

### Stop Database

```bash
docker-compose down
```

### Stop and Remove Volumes (⚠️ destroys data)

```bash
docker-compose down -v
```

### View Logs

```bash
docker-compose logs -f postgres
```

### Access PostgreSQL Shell

```bash
docker-compose exec postgres psql -U rental_user -d rental_crm
```

## 🛠️ Development Commands

### Run Tests

```bash
pytest
# or
python manage.py test
```

### Check Code Quality

```bash
ruff check .
ruff format .
```

### Create New App

```bash
python manage.py startapp apps.properties
# Add to INSTALLED_APPS in config/settings/base.py
```

### Make Migrations (after model changes)

```bash
python manage.py makemigrations
python manage.py migrate
```

### Django Shell

```bash
python manage.py shell
```

### Show URLs

```bash
python manage.py show_urls
```

## 📦 Production Deployment

### 1. Set Production Environment

```bash
export DJANGO_ENV=production
# Or set in .env:
# DJANGO_ENV=production
```

### 2. Use Production Settings

```bash
python manage.py runserver --settings=config.settings.production
```

### 3. Security Checklist

- [ ] Set `DEBUG=False`
- [ ] Use strong `SECRET_KEY`
- [ ] Set `ALLOWED_HOSTS` to your domain
- [ ] Use secure `POSTGRES_PASSWORD`
- [ ] Enable `SECURE_SSL_REDIRECT=True`
- [ ] Configure `CSRF_TRUSTED_ORIGINS`
- [ ] Set up proper email backend
- [ ] Configure logging to files
- [ ] Set up reverse proxy (nginx)
- [ ] Use PostgreSQL connection pooling

## 🔧 Configuration Details

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SECRET_KEY` | Django secret key | Required |
| `DEBUG` | Debug mode | `True` |
| `ALLOWED_HOSTS` | Comma-separated hosts | `localhost,127.0.0.1` |
| `POSTGRES_DB` | Database name | `rental_crm` |
| `POSTGRES_USER` | Database user | `rental_user` |
| `POSTGRES_PASSWORD` | Database password | Required |
| `POSTGRES_HOST` | Database host | `localhost` |
| `POSTGRES_PORT` | Database port | `5432` |
| `BUSINESS_CURRENCY` | Currency code | `INR` |
| `TIME_ZONE` | Timezone | `Asia/Kolkata` |
| `DJANGO_ENV` | Environment selector | `development` |

### Settings Files

- `config/settings/base.py` - Common settings
- `config/settings/development.py` - Dev overrides (debug, console email, etc.)
- `config/settings/production.py` - Production overrides (security, caching, etc.)

## 📋 Planned Modules

- **Core**: Dashboard, settings, common utilities ✓ (auth done)
- **Properties**: Shop/property management (3 shops)
- **Tenants**: Tenant profiles, agreements, documents
- **Finance**: Rent tracking, payments, expenses, reports

## 🐛 Troubleshooting

### Database Connection Failed

```bash
# Check if PostgreSQL is running
docker-compose ps

# Check logs
docker-compose logs postgres

# Verify credentials in .env match docker-compose.yml
```

### Migration Errors

```bash
# Reset migrations (development only!)
python manage.py migrate --fake-initial
# Or delete migration files and recreate:
# find . -path "*/migrations/*.py" -not -name "__init__.py" -delete
# python manage.py makemigrations
# python manage.py migrate
```

### Static Files Not Loading

```bash
python manage.py collectstatic --clear --noinput
```

### Port Already in Use

```bash
# Change port in docker-compose.yml or kill process
# Windows: netstat -ano | findstr :5432
# Linux/macOS: lsof -i :5432
```

### Owner Account Already Exists

If you need to reset the owner account:
1. Stop the server
2. Run: `python manage.py shell -c "from apps.core.models import User; User.objects.filter(role='owner').delete()"`
3. Restart and visit `/setup/` again

## 📄 License

Private use only. Not for public distribution.

## 🤝 Contributing

This is a private project. Family members with access can contribute via the shared repository.

---

**Built with Django & ❤️ for personal rental business management**