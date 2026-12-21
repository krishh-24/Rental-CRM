# Rental CRM — Local Wi-Fi (LAN) Setup & Security Recovery Guide

This guide details how to securely run the **Rental Management CRM** for private family use on your home or office local Wi-Fi network without exposing your computer, database, or sensitive rental records to the public internet.

---

## Architecture Overview

```
                                [ Private Local Wi-Fi Network ]
                                              │
                   ┌──────────────────────────┴──────────────────────────┐
                   ▼                                                     ▼
        [ Family Member Phone / Tablet ]                      [ Family Member Laptop ]
        Connects to: http://192.168.1.15:8000                 Connects to: http://192.168.1.15:8000
        (Individual Login Required)                           (Individual Login Required)
                   │                                                     │
                   └──────────────────────────┬──────────────────────────┘
                                              ▼
                             [ Windows Firewall (Port 8000) ]
                             (Restricted to LocalSubnet ONLY)
                                              │
                                              ▼
                             [ Host Computer (Your PC) ]
                      Django Server listening on 0.0.0.0:8000
                                  DEBUG = False
                                              │
                                              ▼ (Internal Loopback 127.0.0.1:5432)
                             [ Docker PostgreSQL Container ]
                         (ISOLATED — NEVER EXPOSED TO LAN/WIFI)
```

---

## 1. Finding Your Host Computer's Local IP Address

Your host computer is the machine running Docker and the Django server. Other devices on your Wi-Fi will connect using this local IP.

### Method A: Command Prompt / PowerShell
1. Open PowerShell or Command Prompt.
2. Type:
   ```cmd
   ipconfig
   ```
3. Look for your active adapter (e.g., **Wireless LAN adapter Wi-Fi** or **Ethernet adapter**).
4. Find the **IPv4 Address** line:
   ```
   IPv4 Address. . . . . . . . . . . : 192.168.1.15
   ```
   *(Your IP will typically start with `192.168.x.x` or `10.0.x.x`).*

### Method B: Automatic Display
When you run `python manage.py run_lan` or launch `start_lan_server.bat`, the system automatically detects and displays your current IP address and the exact family URL.

---

## 2. Starting Django in LAN Mode

### Option A: One-Click Launcher (Recommended)
Double-click **`start_lan_server.bat`** (or right-click **`start_lan_server.ps1`** and select *Run with PowerShell*).
The script automatically:
1. Verifies that the PostgreSQL container (`rental_crm_postgres`) is running.
2. Activates the Python virtual environment.
3. Launches the server in secure LAN mode with `DEBUG=False`.

### Option B: Command Line
```powershell
.\.venv\Scripts\activate
python manage.py run_lan
```
*Custom Port:*
```powershell
python manage.py run_lan --port 8080
```

---

## 3. Configuring `ALLOWED_HOSTS` & CSRF via Environment

In `.env`, configure the allowed hosts and trusted origins for your home network:

```env
# Server Mode
DJANGO_ENV=lan

# Host IP and local aliases
ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.15

# CSRF Trusted Origins (Required in Django for form submissions when DEBUG=False)
CSRF_TRUSTED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000,http://192.168.1.15:8000
```
> **Tip:** When using `run_lan`, the command automatically inspects the active network interface and appends the detected local IP to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` dynamically.

---

## 4. Windows Firewall Configuration (Local Subnet Only)

To prevent outside connections while allowing family devices on your Wi-Fi to access the CRM, create a Windows Firewall rule that restricts incoming traffic on port 8000 to the **LocalSubnet**.

### Open an Administrator PowerShell and run:

```powershell
# Add Inbound Rule restricting Port 8000 to the Trusted Local Subnet
New-NetFirewallRule -DisplayName "Rental CRM - Private LAN Only" `
                    -Direction Inbound `
                    -LocalPort 8000 `
                    -Protocol TCP `
                    -Action Allow `
                    -RemoteAddress LocalSubnet `
                    -Profile Private,Domain
```

### Why this is safe:
- `-RemoteAddress LocalSubnet`: Devices outside your local router cannot connect.
- `-Profile Private,Domain`: If you connect your laptop to public airport or coffee shop Wi-Fi (Public profile), Windows automatically blocks all incoming access.
- Port 5432 (PostgreSQL) is **NOT** opened in the firewall. Only Django on your host talks to PostgreSQL.

### To remove the rule if needed:
```powershell
Remove-NetFirewallRule -DisplayName "Rental CRM - Private LAN Only"
```

---

## 5. Security Invariant: DEBUG Disabled in LAN Mode

When running in LAN mode (`DJANGO_ENV=lan` or `config.settings.lan`):
- `DEBUG = False` is enforced at the settings level.
- Technical stack traces, secret database credentials, and internal file paths are never displayed on family screens in case of an error.
- Static assets (CSS, JavaScript, Bootstrap icons) are served securely and efficiently by **WhiteNoise**.

---

## 6. Individual Family Member Logins & Roles

To maintain an immutable audit trail and prevent accidental overwrites:
1. **Never share the Owner password.**
2. As the Owner, navigate to **Family Members** (`/accounts/users/`) &rarr; **Add Family Member**.
3. Create individual accounts for each family member with their own username, email, and password.
4. Each rent collection, expense entry, or lease record stamped with `created_by` will accurately record who created it.

---

## 7. Restricted Owner-Only Operations

The CRM strictly separates operational access from administrative control using `OwnerRequiredMixin`:

| Operation | Family Member | Owner |
|---|:---:|:---:|
| View Dashboard & Analytics | Allowed | Allowed |
| View Shops, Tenants & Leases | Allowed | Allowed |
| Record Rent Payments | Allowed | Allowed |
| Record Property Expenses & Other Income | Allowed | Allowed |
| View Financial Reports & Export Excel/PDF | Allowed | Allowed |
| **Manage Family Accounts** (`/accounts/users/`) | **Blocked (Redirected)** | **Full Access** |
| **Modify Opening Capital Balance** (`/finance/opening-balance/`) | **Blocked (Redirected)** | **Full Access** |
| **Soft-Void Financial Transactions** (`/finance/transactions/<id>/void/`) | **Blocked (Redirected)** | **Full Access** |
| **Soft-Void Rent Payments** (`/rentals/payments/<id>/void/`) | **Blocked (Redirected)** | **Full Access** |
| **Delete Commercial Shops** (`/rentals/shops/<id>/delete/`) | **Blocked (Redirected)** | **Full Access** |

---

## 8. Session & CSRF Security

In LAN mode:
- `SESSION_COOKIE_HTTPONLY = True`: Prevents client-side scripts from reading session tokens.
- `SESSION_COOKIE_SECURE = False`: Required for local Wi-Fi HTTP communication.
- `SESSION_COOKIE_SAMESITE = 'Lax'`: Protects against Cross-Site Request Forgery while allowing standard family navigation.
- `SESSION_EXPIRE_AT_BROWSER_CLOSE = True`: Logs out family sessions when they close their mobile browser.
- `SESSION_COOKIE_AGE = 43200`: Sessions automatically expire after 12 hours.

---

## 9. Protected Media Files & Receipt Privacy

Uploaded bills, receipts, and invoices stored in `media/receipts/` contain sensitive financial details.
- Direct file access via `/media/...` is intercepted by `protected_media_serve`.
- **Unauthenticated requests** are redirected to the Login page (`/login/?next=...`).
- **Path Traversal Protection**: Any attempt to inject `../` to access system or application files is blocked by Django's `safe_join` and returns an immediate HTTP 404.

---

## 10. Automated PostgreSQL Backups

### Manual Backup (CLI / Batch):
Double-click **`backup_database.bat`** or run:
```powershell
python manage.py backup_db
```
This performs a full database dump into the `backups/` directory:
```
backups/rental_crm_backup_20261120_125901.sql
```
Older backups beyond the last 30 runs are rotated automatically.

### Automated Daily Backup via Windows Task Scheduler:
1. Press `Win + R`, type `taskschd.msc`, and press **Enter**.
2. Click **Create Basic Task...** in the right-hand panel.
3. Name: `Rental CRM Daily Database Backup`.
4. Trigger: **Daily** (e.g., at `11:00 PM`).
5. Action: **Start a program**.
6. Program/script: `E:\Claude-Code\rental_crm\backup_database.bat`
7. Start in: `E:\Claude-Code\rental_crm\`
8. Click **Finish**.

---

## 11. Database Recovery & Restore Procedures

If your database ever needs to be restored to a previous snapshot:

1. Identify the backup file in `backups/` you wish to restore:
   ```cmd
   dir backups\*.sql
   ```
2. Run the restore command:
   ```powershell
   python manage.py restore_db --file backups/rental_crm_backup_YYYYMMDD_HHMMSS.sql
   ```
3. Type `yes` when prompted.
4. Run the integrity check to verify the restored database:
   ```powershell
   python manage.py check_db_integrity
   ```

---

## 12. Database Integrity Check

Double-click **`check_integrity.bat`** or run:
```powershell
python manage.py check_db_integrity
```

### What it verifies:
1. PostgreSQL engine connectivity and version.
2. Status of all database migrations.
3. Single active lease constraint per shop.
4. Reconciliation of rent charges against payment logs.
5. 1:1 parity between rent payments and the central financial ledger.
6. Central ledger balance formula:
   $$\text{Available Balance} = \text{Opening Balance} + \text{Actual Income Received} - \text{Actual Expenses Paid}$$

---

## 13. What Happens When the Host Computer is Turned Off?

Because this is a private, local-first system hosted on your computer:
1. **Offline State:** When the host computer is shut down, put to sleep, or disconnected from the Wi-Fi, family phones and laptops will simply display *"Cannot connect to server"* or *"Server not responding"*.
2. **Zero Data Loss:** All data is already written and committed to the PostgreSQL database on disk. No unsaved records are lost.
3. **Recovery:** Once you boot the computer, start Docker Desktop, and run `start_lan_server.bat`, all family members can immediately refresh their browsers and log back in.
4. **Preventing Mid-Session Disconnects:** If family members are actively reviewing records, ensure your host computer is plugged into power and your Windows Sleep setting is set to *"Never sleep when plugged in"* during business hours:
   - *Windows Settings &rarr; System &rarr; Power & battery &rarr; Screen and sleep*.

---

## 14. Isolation from the Public Internet

To guarantee 100% privacy for your family rental finances:
1. **NO Port Forwarding:** Never open port 8000 or port 5432 on your home Wi-Fi router.
2. **NO Dynamic DNS / DMZ:** Do not configure DDNS (e.g. No-IP, DuckDNS) or put the host in your router's DMZ.
3. **Database Isolation:** PostgreSQL is mapped only to `127.0.0.1:5432` on your local host; family devices on the Wi-Fi cannot query PostgreSQL directly—they can only interact through Django's authenticated web interface.
4. **No Secrets in Version Control:** Passwords, secret keys, and database credentials remain stored in your local `.env` file, which is ignored by `.gitignore`.
