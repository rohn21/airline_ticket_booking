# ✈️ Airline Booking System

A production-grade **Django REST API** for airline ticket booking — covering flight inventory management, user authentication, booking lifecycle, async notifications, and PDF ticket generation with QR codes.

---

## 🚀 Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | Django 5.2.4 + Django REST Framework 3.16 |
| Auth | dj-rest-auth 7 + django-allauth 65 + SimpleJWT 5.5 |
| Database | PostgreSQL (psycopg2-binary) |
| Cache | Redis (django-redis, DB 2) |
| Task Queue | Celery 5.5 + Redis broker (DB 0) |
| Task Results | django-celery-results (stored in PostgreSQL) |
| Beat Scheduler | django-celery-beat |
| PDF Tickets | ReportLab 5.0 |
| QR Codes | qrcode 8.2 |
| Web Server | Gunicorn 23.0 |
| Reverse Proxy | Nginx |
| Containerisation | Docker |

---

## 📁 Project Structure

```
airline_booking_system/
│
├── manage.py
│
├── config/                          # Django core configuration
│   ├── celery.py                    # Celery app entry point
│   ├── urls.py                      # Root URL conf → /api/v1/ + /admin/
│   ├── wsgi.py / asgi.py
│   └── settings/
│       ├── base.py                  # Shared settings (DB, JWT, Celery, Cache)
│       ├── dev.py                   # Development overrides
│       └── prod.py                  # Production overrides
│
├── core/                            # Shared abstract base
│   └── models.py                    # BaseModel: UUID PK, soft-delete, timestamps
│
├── accounts/                        # User & profile management
│   ├── models.py                    # User (email-based), Profile (1:1 with User)
│   ├── serializers.py               # CustomRegisterSerializer, ProfileSerializer
│   ├── views.py                     # ProfileDetailUpdateView (/me/)
│   ├── urls.py                      # /auth/, /auth/registration/, /me/
│   └── signals.py                   # Auto-creates Profile on User post_save
│
├── flights/                         # Flight inventory
│   ├── models.py                    # Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule
│   ├── serializers.py               # Read + Write serializer pairs
│   ├── views.py                     # ModelViewSets with Redis caching + bulk ops
│   ├── urls.py                      # DRF Router + /bulk-update/ paths
│   └── tasks.py                     # Cache warm/invalidation Celery tasks
│
├── bookings/                        # Booking lifecycle
│   ├── models.py                    # Booking, Passenger, SeatAssignment, BookingAudit
│   ├── serializers.py               # Create/Read/Cancel/Confirm serializers
│   ├── views.py                     # BookingViewSet + cancel/confirm custom actions
│   ├── urls.py                      # DRF Router
│   └── tasks.py                     # Email + ticket + audit Celery tasks
│
├── notifications/                   # Notification system
│   ├── models.py                    # NotificationTemplate, Notification
│   ├── views.py                     # NotificationViewSet (read + mark-read actions)
│   ├── urls.py
│   ├── tasks.py                     # send_notification_task (Celery)
│   └── services/
│       ├── notification_service.py  # NotificationService.send() — central dispatch
│       └── email_service.py         # EmailService.send_email() — Django send_mail wrapper
│
├── tickets/                         # Ticket generation
│   ├── views.py                     # TicketDownloadView, TicketQRView
│   ├── urls.py                      # /tickets/<pnr>/download/ + /tickets/<pnr>/qr/
│   └── services/
│       ├── ticket_service.py        # TicketService.generate_and_save()
│       ├── pdf_service.py           # PDFService.generate_ticket_pdf() — ReportLab
│       └── qr_service.py            # QRService.generate_qr_bytes()
│
├── payments/                        # ⚠️ Stub — not yet implemented
├── travel_core/                     # ⚠️ Stub — placeholder
├── operations/                      # Management commands (empty)
├── common/                          # Shared middleware/decorators (empty)
│
├── api/
│   └── v1/
│       └── urls.py                  # Aggregates all app URLs under /api/v1/
│
├── requirements/
│   └── base.txt                     # All dependencies
│
├── gunicorn/                        # Gunicorn startup scripts
├── nginx/                           # Nginx config
├── docker/                          # Docker config
├── scripts/                         # Shell helper scripts
├── fixtures/                        # Data fixtures
├── static/ / media/                 # Static & media file roots
└── tests/                           # Project-level test cases
```

---

## ⚙️ Setup & Running

### Prerequisites
- Python 3.11+
- PostgreSQL running (create DB matching `.env`)
- Redis running on `localhost:6379`

### Environment Variables

Copy `.env` (or `.env(dev)`) and fill in:
```env
SECRET_KEY=your-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DB_NAME=airline_db
DB_USER=postgres
DB_PASSWORD=yourpassword
DB_HOST=localhost
DB_PORT=5432
CELERY_BROKER_URL=redis://localhost:6379/0
REDIS_URL=redis://127.0.0.1:6379/2
```

### Start Development Server
```bash
export DJANGO_SETTINGS_MODULE=config.settings.dev
python manage.py migrate
python manage.py runserver
```

### Start Celery Worker
```bash
celery -A config.celery worker -l info
```

### Start Celery Beat (Periodic Tasks)
```bash
celery -A config.celery beat -l info
```

### Celery Flower (Task Monitoring Dashboard)
```bash
celery -A config.celery flower --port=5555
# Visit: http://127.0.0.1:5555
```

### Production (Gunicorn)
```bash
export DJANGO_SETTINGS_MODULE=config.settings.prod
./gunicorn/start.sh
```

---

## 🔐 Authentication

Uses **JWT** via SimpleJWT + dj-rest-auth + django-allauth.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/auth/registration/` | POST | Register with email + password (+ optional first/last name) |
| `/api/v1/auth/login/` | POST | Login → returns `access` + `refresh` tokens |
| `/api/v1/auth/logout/` | POST | Blacklists refresh token |
| `/api/v1/auth/token/refresh/` | POST | Get new access token using refresh |
| `/api/v1/me/` | GET / PATCH | View / update own profile |

**Token config:** Access = 60 min · Refresh = 7 days · Rotate on refresh · Blacklist after rotation

**Usage:**
```
Authorization: Bearer <access_token>
```

---

## 📋 Core API Endpoints

### ✈️ Flights (`/api/v1/`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET / POST | `/airports/` | List airports / Create (single or bulk list) |
| PUT | `/airports/bulk-update/` | Bulk update airports |
| GET / POST | `/airlines/` | List / Create airlines |
| GET / POST | `/aircrafts/` | List / Create aircraft |
| GET / POST | `/routes/` | List / Create routes |
| GET / POST | `/fare_classes/` | List / Create fare classes |
| GET / POST | `/fare_rules/` | List / Create fare rules |
| GET / POST | `/flights/` | List (Redis cached) / Create flights |
| GET / PATCH | `/flights/{id}/` | Retrieve / Update flight |
| PUT | `/flights/bulk-update/` | Bulk update flights |

**Filtering flights:**
```
GET /api/v1/flights/?origin=<uuid>&destination=<uuid>&departure_date=2026-10-15&status=scheduled
```

### 📦 Bookings (`/api/v1/`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/bookings/` | Create booking with passengers |
| GET | `/bookings/` | List bookings |
| GET | `/bookings/{id}/` | Full booking detail (nested passengers, audits) |
| PATCH | `/bookings/{id}/` | Update contact email / phone / remarks |
| POST | `/bookings/{id}/cancel/` | Cancel booking |
| POST | `/bookings/{id}/confirm/` | Confirm → triggers email + PDF generation |

**Create booking request body:**
```json
{
  "flight_id": "<uuid>",
  "fare_rule_id": "<uuid>",
  "contact_email": "user@example.com",
  "contact_phone": "+919876543210",
  "passengers": [
    {
      "first_name": "John",
      "last_name": "Doe",
      "date_of_birth": "1990-01-15",
      "passenger_type": "adult",
      "gender": "male",
      "passport_number": "A1234567",
      "passport_expiry": "2030-01-01",
      "seat_number": "12A"
    }
  ]
}
```

### 🎟️ Tickets (`/api/v1/`)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/tickets/<pnr>/download/` | JWT (owner / staff) | Download PDF boarding pass |
| GET | `/tickets/<pnr>/qr/` | JWT (owner / staff) | Get QR code PNG image |

### 🔔 Notifications (`/api/v1/`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/notifications/` | List own notifications |
| PATCH | `/notifications/{id}/read/` | Mark single notification as read |
| POST | `/notifications/read-all/` | Mark all as read |
| GET | `/notifications/unread-count/` | Get unread count |
| CRUD | `/notification-templates/` | Admin: manage email templates |

---

## 🔄 End-to-End Booking Flow

```
1. Register / Login → JWT token
         │
2. Browse flights (GET /flights/)  ← served from Redis cache
         │
3. POST /bookings/
   ├── Validate: fare_rule ↔ flight, seats available, no duplicate seats
   ├── Create Booking (status=HELD) + bulk-create Passengers
   ├── [Celery] send_booking_created_email  → NotificationService → EmailService
   └── [Celery] refresh_flight_cache        → warm Redis
         │
4. POST /bookings/{id}/confirm/
   ├── Status → CONFIRMED, payment_status → SUCCESS
   ├── [Celery] send_booking_confirmed_email → Email to contact
   ├── [Celery] generate_ticket_artifact
   │     → TicketService.generate_and_save()
   │         → PDFService (ReportLab) + QRService (qrcode)
   │         → Save to media/tickets/ticket_{PNR}.pdf
   │         → Update Booking.ticket_url
   └── [Celery] refresh_flight_cache
         │
5. GET /tickets/{pnr}/download/  → Stream PDF to client
   GET /tickets/{pnr}/qr/       → Return QR PNG
```

---

## 🗃️ Data Models Summary

### `core.BaseModel` (abstract — inherited by ALL models)
- `id` → UUID (PK)
- `created_at`, `updated_at` → auto timestamps
- `is_deleted`, `deleted_at` → soft delete support

### `accounts.User`
Email-based auth (`AbstractBaseUser`). Manager filters out soft-deleted users by default.

### `accounts.Profile`
OneToOne to User. First name, last name, phone, DOB, gender, address, nationality, profile pic.
Auto-created via `post_save` signal on User creation.

### `flights.Flight`
Links Airline + Route + Aircraft. Tracks `departure_time`, `arrival_time`, `status`, `seats_available`, `gate`, `terminal`.

### `flights.FareRule`
Per-Flight pricing: links Flight + FareClass, stores `price`, `currency`, `refundable`, `baggage_allowance_kg`, `seat_count`.

### `bookings.Booking`
Core booking record. Auto-generates unique `pnr` (6-char). Tracks `booking_status` (DRAFT→HELD→CONFIRMED→TICKETED/CANCELLED/EXPIRED), `payment_status`, `total_amount`, `ticket_url`.

### `bookings.Passenger`
Per-traveller data linked to a Booking: name, DOB, passport, seat_number, meal_preference.

### `bookings.BookingAudit`
Immutable audit trail. Created via Celery task on every status change.

### `notifications.Notification`
Persistent record of every notification attempt. Tracks channel, status (PENDING/SENT/FAILED/READ), reference to originating entity (reference_type + reference_id).

---

## ⚡ Async Architecture

All side-effects (email, cache warming, ticket generation, audit logging) are dispatched via **Celery tasks** using `transaction.on_commit()` — ensuring tasks fire only after the DB transaction commits successfully.

```
BookingViewSet.create()
  └── transaction.atomic { save booking + passengers }
       └── on_commit:
             send_booking_created_email.delay()
             refresh_flight_cache.delay()
```

This prevents ghost tasks on transaction rollback.

---

## 🧩 Module Dependency Graph

```
bookings/tasks.py
  ├── → notifications/services/notification_service.py
  ├── → tickets/services/ticket_service.py
  └── → flights/tasks.py (refresh_flight_cache)

tickets/services/ticket_service.py
  ├── → tickets/services/pdf_service.py
  ├── → tickets/services/qr_service.py
  └── → bookings/models.py

notifications/services/notification_service.py
  ├── → notifications/tasks.py
  └── → notifications/models.py

notifications/tasks.py
  └── → notifications/services/email_service.py

bookings/serializers.py
  ├── → flights/models.py
  ├── → flights/serializers.py
  └── → bookings/tasks.py (create_booking_audit_log)
```

---

## 🔧 Pending / In Progress

| Feature | Status |
|---------|--------|
| Payment gateway (Stripe/Razorpay) | ⚠️ Not started — `payments/` is a stub |
| Atomic seat allocation (`select_for_update`) | ⚠️ `allocate_seats()` method exists, not wired in |
| SMTP email backend | ⚠️ Currently `console.EmailBackend` |
| Mandatory email verification | ⚠️ Commented out in settings |
| Rate limiting / throttling | ⚠️ Commented out in settings |
| Production-grade permissions (IsAuthenticated everywhere) | ⚠️ Most endpoints use `AllowAny` |
| Management commands (`import_routes`, `seed_users`) | ⚠️ Directory exists, no commands |
| Test coverage (bookings, flights, auth) | ⚠️ Partial — notifications has tests |

---

## 📄 Additional Documents

- **[HANDOFF.md](HANDOFF.md)** — Deep-dive technical handoff: flow diagrams, file-level usage, cross-module dependencies, design decisions

---

## 📝 License

Internal project — not licensed for public distribution.