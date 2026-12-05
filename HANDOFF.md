# ✈️ Airline Booking System — Project Handoff Document

> **Date:** September 26, 2026
> **Project:** `airline_booking_system`
> **Stack:** Django 5.2.4 · DRF · PostgreSQL · Redis · Celery · JWT (SimpleJWT) · dj-rest-auth/allauth
> **Status:** Active development — core booking + notification + ticket pipeline functional

---

## 1. Project Overview

A production-grade airline ticket booking backend built as a modular Django REST API. It supports user registration/authentication, flight inventory management, booking lifecycle, async email notifications, and PDF ticket generation with QR codes.

---

## 2. App Module Map

| App | Purpose | Status |
|-----|---------|--------|
| `core` | Shared `BaseModel` (UUID PK, soft-delete, timestamps) | ✅ Complete |
| `accounts` | Custom `User` + `Profile`, JWT auth via dj-rest-auth+allauth | ✅ Complete |
| `flights` | Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule | ✅ Complete |
| `bookings` | Booking, Passenger, SeatAssignment, BookingAudit | ✅ Complete |
| `notifications` | Notification, NotificationTemplate, email dispatch service | ✅ Complete |
| `tickets` | PDF (ReportLab), QR (qrcode) ticket generation service | ✅ Complete |
| `payments` | Stub only — models.py is empty (placeholder) | ⚠️ Not Started |
| `travel_core` | Stub — placeholder for shared travel entity refactor | ⚠️ Unused |
| `operations` | Management commands shell (no commands implemented yet) | ⚠️ Empty |
| `common` | Middleware + decorators directory (no files yet) | ⚠️ Empty |
| `api/v1` | URL aggregation entry point | ✅ Active |

---

## 3. Architecture & Layering

```
HTTP Client
    │
    ▼
config/urls.py          ← root router
    │
    ▼
api/v1/urls.py          ← aggregates all app URLs under /api/v1/
    │
    ├── accounts/urls.py      → dj-rest-auth auth + /me/ profile
    ├── flights/urls.py       → DRF Router: airports, airlines, aircrafts, routes, fare_classes, fare_rules, flights
    ├── bookings/urls.py      → DRF Router: bookings + cancel/confirm custom actions
    ├── notifications/urls.py → DRF Router: notifications, notification-templates
    └── tickets/urls.py       → Direct paths: /tickets/<pnr>/download/ and /tickets/<pnr>/qr/
```

**Settings layering:**
```
config/settings/
  base.py   ← shared: DB, INSTALLED_APPS, REST_FRAMEWORK, CELERY, CACHES, JWT
  dev.py    ← overrides for local development
  prod.py   ← overrides for production (Gunicorn/Nginx)
```

---

## 4. Data Model Relationships

```
core.BaseModel (abstract — UUID PK, soft-delete, timestamps)
   │
   ├── accounts.User           ← FK ← bookings.Booking.user
   │      └── accounts.Profile (OneToOne → User, auto-created via signal)
   │
   ├── flights.Airport         ← FK ← flights.Route.origin / .destination
   ├── flights.Airline         ← FK ← flights.Flight.airline
   ├── flights.Aircraft        ← FK ← flights.Flight.aircraft
   ├── flights.Route           ← FK ← flights.Flight.route
   ├── flights.FareClass       ← FK ← flights.FareRule.fare_class
   ├── flights.Flight          ← FK ← bookings.Booking.flight
   │                           ← FK ← bookings.SeatAssignment.flight
   ├── flights.FareRule        ← FK ← bookings.Booking.fare_rule
   │
   ├── bookings.Booking        ← FK (CASCADE) ← bookings.Passenger.booking
   │                           ← FK (CASCADE) ← bookings.SeatAssignment.booking
   │                           ← FK (CASCADE) ← bookings.BookingAudit.booking
   │
   ├── notifications.NotificationTemplate  ← FK ← notifications.Notification.template
   └── notifications.Notification          → user FK → accounts.User
```

---

## 5. End-to-End Booking Flow

### Step 1 — User Authentication

| File | Role |
|------|------|
| `accounts/models.py` | `User` (AbstractBaseUser, email login), `Profile` (auto-created via signal) |
| `accounts/serializers.py` | `CustomRegisterSerializer` — email-only reg with first/last name; `ProfileSerializer` |
| `accounts/signals.py` | `post_save` on User → auto-creates `Profile`; `email_confirmed` signal → sets `is_email_verified=True` |
| `accounts/urls.py` | `/auth/` (dj-rest-auth) · `/auth/registration/` · `/me/` |
| `accounts/views.py` | `ProfileDetailUpdateView` — GET/PATCH own profile |
| `config/settings/base.py` | JWT config: 60m access, 7d refresh, rotate + blacklist enabled |

**Auth flow:**
```
POST /api/v1/auth/registration/
  → CustomRegisterSerializer.save() [atomic]
  → User created → post_save signal → Profile.objects.create(user=instance)
  → returns JWT access + refresh tokens

POST /api/v1/auth/login/
  → returns access + refresh tokens

Bearer <access_token> used on all protected endpoints
```

---

### Step 2 — Flight Inventory Setup (Admin/Operator)

All ViewSets support **bulk create** (POST a list) and **bulk update** (`PUT /bulk-update/` a list):

| File | Models Served | Key Behaviour |
|------|--------------|---------------|
| `flights/models.py` | `Airport`, `Airline`, `Aircraft`, `Route`, `Flight`, `FareClass`, `FareRule` | All extend `BaseModel` |
| `flights/serializers.py` | Read + Write serializer pairs for every model | `FlightReadSerializer` nests airline, route, aircraft, fare_rules |
| `flights/views.py` | One `ModelViewSet` per model + `FlightFilter` (django-filters) | `FlightViewSet` has Redis cache layer |
| `flights/urls.py` | DRF DefaultRouter; each resource also has a `/bulk-update/` sub-path | — |
| `flights/tasks.py` | Celery tasks: cache warm/invalidation | All use `autoretry_for`, `retry_backoff`, `max_retries=3` |

**Flight cache flow (Redis, 15 min TTL):**
```
GET /api/v1/flights/
  → FlightViewSet.list()
  → search param present? → bypass cache, query DB directly
  → check cache key "flights:list:all"
  → HIT  → return json.loads(cached) immediately
  → MISS → super().list() → store JSON in Redis → return response

POST / PATCH /api/v1/flights/{id}/
  → transaction.atomic { serializer.save() }
  → transaction.on_commit:
      refresh_flight_cache.delay(flight_id)       chains:
          warm_flight_detail_cache.delay(flight_id) → Redis key "flights:detail:{id}"
          warm_flight_list_cache.delay()            → Redis key "flights:list:all"
      refresh_flight_fare_rules.delay(flight_id)
      create_flight_audit_log.delay(flight_id, event, meta)
```

**`FlightFilter` fields:** `origin` (UUID), `destination` (UUID), `airline` (UUID), `flight_type`, `departure_date`, `status`

---

### Step 3 — Booking Creation

| File | Role |
|------|------|
| `bookings/models.py` | `Booking` (PNR auto-gen, status FSM, totals), `Passenger` (per-traveller detail), `SeatAssignment` (OneToOne per passenger per flight), `BookingAudit` (immutable trail) |
| `bookings/serializers.py` | `BookingCreateSerializer` (validation + atomic create + audit log trigger), `BookingReadSerializer` (nested flight, fare_rule, passengers, audits), `BookingContactUpdateSerializer`, `BookingCancelSerializer`, `BookingConfirmSerializer` |
| `bookings/views.py` | `BookingViewSet` (CRUD + `cancel` + `confirm` custom actions); `_fetch_booking_for_response()` helper |
| `bookings/tasks.py` | `send_booking_created_email`, `send_booking_confirmed_email`, `generate_ticket_artifact`, `create_booking_audit_log` |

**`POST /api/v1/bookings/` detailed flow:**
```
BookingViewSet.create(request)
  │
  ├── BookingCreateSerializer.validate(attrs)
  │     • fare_rule.flight == flight ✓
  │     • seats_available >= len(passengers) ✓
  │     • fare_rule.seat_count >= len(passengers) ✓
  │     • no duplicate seat_numbers in request ✓
  │
  ├── @transaction.atomic  BookingCreateSerializer.create(validated_data)
  │     • total_amount = fare_rule.price × passenger_count
  │     • Booking.objects.create(status=HELD, payment_status=PENDING, ...)
  │     • PNR: auto-generated unique 6-char uppercase+digit string (collision-safe loop)
  │     • Passenger.objects.bulk_create([...])
  │     • on_commit → create_booking_audit_log.delay("booking_created", ...)
  │
  ├── on_commit → send_booking_created_email.delay(booking_id)
  ├── on_commit → refresh_flight_cache.delay(flight_id)
  │
  ├── _fetch_booking_for_response(booking.id)
  │     select_related: user, flight, route.origin/destination, airline, aircraft, fare_rule
  │     prefetch_related: passengers, seat_assignments, audits
  │
  └── Response(BookingReadSerializer(booking).data, status=201)
```

**Booking status states:**
`DRAFT` → `HELD` → `PAYMENT_PENDING` → `CONFIRMED` → `TICKETED`
`CANCELLED`, `EXPIRED` (terminal states)

---

### Step 4 — Booking Confirmation

```
POST /api/v1/bookings/{id}/confirm/
  │
  ├── BookingConfirmSerializer.validate()
  │     • not CANCELLED or EXPIRED ✓
  │     • not already CONFIRMED or TICKETED ✓
  │
  ├── @transaction.atomic  BookingConfirmSerializer.save()
  │     • booking_status = CONFIRMED
  │     • payment_status = SUCCESS  ← placeholder until payments gateway integration
  │     • confirmed_at = timezone.now()
  │     • on_commit → create_booking_audit_log.delay("booking_confirmed", ...)
  │
  ├── on_commit → send_booking_confirmed_email.delay(booking_id)
  ├── on_commit → generate_ticket_artifact.delay(booking_id)
  ├── on_commit → refresh_flight_cache.delay(flight_id)
  │
  └── Response(BookingReadSerializer(booking).data, status=200)
```

> **NOTE:** `payments` app is not yet integrated. The confirm action manually sets `payment_status = SUCCESS` as a placeholder. Real payment gateway (Stripe/Razorpay) integration is pending.

---

### Step 5 — Ticket Generation (Celery Async)

| File | Role |
|------|------|
| `bookings/tasks.py` → `generate_ticket_artifact` | Celery shared_task — entry point, calls `TicketService.generate_and_save(booking_id)` |
| `tickets/services/ticket_service.py` → `TicketService.generate_and_save()` | Fetches booking with all relations; builds context dict; calls `PDFService`; saves PDF to `media/tickets/ticket_{PNR}.pdf`; updates `Booking.ticket_url` field |
| `tickets/services/pdf_service.py` → `PDFService.generate_ticket_pdf(context)` | ReportLab `SimpleDocTemplate`: header row (airline name + PNR + QR image), flight details table, passenger details table, travel notice footer |
| `tickets/services/qr_service.py` → `QRService.generate_qr_bytes(pnr)` | Generates PNG QR code bytes encoding the PNR string |
| `tickets/views.py` → `TicketDownloadView` | `GET /tickets/<pnr>/download/` — auth required + ownership check (staff or booking owner); calls `TicketService.generate_and_save()` on-demand; streams PDF as `application/pdf` response |
| `tickets/views.py` → `TicketQRView` | `GET /tickets/<pnr>/qr/` — same auth; returns QR PNG inline |
| `tickets/urls.py` | Path-based routing (not Router) |

**PDF content structure:** `ELECTRONIC TICKET` header · PNR · QR code → Flight details table (flight no., origin, destination, departure, arrival, terminal, gate, fare class, status, total paid) → Passenger table (name, type, seat) → Travel notice

---

### Step 6 — Notification Dispatch

| File | Role |
|------|------|
| `bookings/tasks.py` → `send_booking_created_email` / `send_booking_confirmed_email` | Celery tasks — fetch booking, build context dict, call `NotificationService.send()` |
| `notifications/services/notification_service.py` → `NotificationService.send()` | Resolves `NotificationTemplate` by `event_code`; formats subject/body from template; creates `Notification` DB record; fires `send_notification_task.delay(notification_id)` |
| `notifications/tasks.py` → `send_notification_task` | Fetches `Notification`; routes by `channel`; for EMAIL channel: calls `EmailService.send_email()`; marks `status=SENT` / `sent_at=now()` |
| `notifications/services/email_service.py` → `EmailService.send_email()` | Thin wrapper over Django `send_mail()`; logs success/failure |
| `notifications/models.py` | `NotificationTemplate` (code, channel, subject, body_text, body_html); `Notification` (user FK, channel, status, sent_at, read_at, reference_type, reference_id, metadata JSON) |
| `notifications/views.py` | `NotificationViewSet` (read-only, filtered to `request.user`) + `mark_as_read`, `mark_all_as_read`, `unread_count` custom actions; `NotificationTemplateViewSet` (admin-only CRUD) |

**Event codes:**
| Code | Trigger |
|------|---------|
| `BOOKING_CREATED` | `send_booking_created_email` task |
| `BOOKING_CONFIRMED` | `send_booking_confirmed_email` task |

> **NOTE:** `NotificationTemplate` rows with these codes must be seeded. If absent, `NotificationService.send()` gracefully falls back to `custom_subject`/`custom_body` passed by the caller — no crash.

**Full notification chain:**
```
booking confirm
  → on_commit → send_booking_confirmed_email.delay(booking_id)
      → NotificationService.send(event_code="BOOKING_CONFIRMED", ...)
          → Notification.objects.create(status=PENDING)
          → send_notification_task.delay(notification_id)
              → EmailService.send_email([recipient_email], subject, body)
              → notification.status = SENT; notification.sent_at = now()
```

---

## 6. Async Task Inventory (Celery)

```
Broker:  Redis (CELERY_BROKER_URL → redis://localhost:6379/0)
Backend: django-db (django_celery_results — stored in PostgreSQL)
Beat:    django_celery_beat (periodic task scheduling, admin-configurable)
```

| Task | Module | Trigger Point |
|------|--------|---------------|
| `refresh_flight_cache` | `flights/tasks.py` | After single flight create/update |
| `warm_flight_list_cache` | `flights/tasks.py` | Chained from `refresh_flight_cache` |
| `warm_flight_detail_cache` | `flights/tasks.py` | Chained from `refresh_flight_cache` |
| `invalidate_flight_cache` | `flights/tasks.py` | Flight delete / status change |
| `bulk_refresh_flights` | `flights/tasks.py` | After bulk create/update |
| `create_flight_audit_log` | `flights/tasks.py` | After any flight CRUD |
| `send_booking_created_email` | `bookings/tasks.py` | `on_commit` after booking created |
| `send_booking_confirmed_email` | `bookings/tasks.py` | `on_commit` after booking confirmed |
| `generate_ticket_artifact` | `bookings/tasks.py` | `on_commit` after booking confirmed |
| `create_booking_audit_log` | `bookings/tasks.py` | `on_commit` after booking state changes |
| `send_notification_task` | `notifications/tasks.py` | After `NotificationService.send()` |

All tasks: `bind=True`, `autoretry_for=(Exception,)`, `retry_backoff=True`, `max_retries=3`

---

## 7. Caching Strategy

| Cache Key | TTL | Content | Warmed By |
|-----------|-----|---------|-----------|
| `flights:list:all` | 15 min | Full serialized flight list (JSON string) | `warm_flight_list_cache` |
| `flights:detail:{flight_id}` | 15 min | Single flight serialized (JSON string) | `warm_flight_detail_cache` |

- Backend: **django-redis** → Redis DB 2 (`REDIS_URL`)
- Search queries always bypass the list cache (real-time DB result)
- Cache miss: DB queried, result stored, response returned
- Cache hit: `json.loads(cached)` returned directly — no DB hit

---

## 8. Complete API Endpoint Reference

### Auth & Profile
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/api/v1/auth/registration/` | Open | Register user |
| POST | `/api/v1/auth/login/` | Open | Login → JWT tokens |
| POST | `/api/v1/auth/logout/` | JWT | Logout (blacklist refresh) |
| POST | `/api/v1/auth/token/refresh/` | Open | Refresh access token |
| GET/PATCH | `/api/v1/me/` | JWT | Own profile |

### Flight Inventory
| Method | Endpoint | Auth | Notes |
|--------|----------|------|-------|
| GET/POST | `/api/v1/airports/` | Open | Single or list (bulk create) |
| PUT | `/api/v1/airports/bulk-update/` | Open | Bulk update by ID |
| GET/POST | `/api/v1/airlines/` | Open | Single or list |
| PUT | `/api/v1/airlines/bulk-update/` | Open | — |
| GET/POST | `/api/v1/aircrafts/` | Open | Single or list |
| PUT | `/api/v1/aircrafts/bulk-update/` | Open | — |
| GET/POST | `/api/v1/routes/` | Open | Single or list |
| PUT | `/api/v1/routes/bulk-update/` | Open | — |
| GET/POST | `/api/v1/fare_classes/` | Open | — |
| PUT | `/api/v1/fare_classes/bulk-update/` | Open | — |
| GET/POST | `/api/v1/fare_rules/` | Open | — |
| PUT | `/api/v1/fare_rules/bulk-update/` | Open | — |
| GET/POST | `/api/v1/flights/` | Open | List (Redis cached) / Create |
| GET | `/api/v1/flights/{id}/` | Open | Detail (Redis cached) |
| PATCH | `/api/v1/flights/{id}/` | Open | Update (invalidates cache) |
| PUT | `/api/v1/flights/bulk-update/` | Open | Bulk update |

### Bookings
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/api/v1/bookings/` | Open | List all bookings |
| POST | `/api/v1/bookings/` | Open | Create booking + passengers |
| GET | `/api/v1/bookings/{id}/` | Open | Full booking detail |
| PATCH | `/api/v1/bookings/{id}/` | Open | Update contact info/remarks |
| DELETE | `/api/v1/bookings/{id}/` | Open | Soft-delete booking |
| POST | `/api/v1/bookings/{id}/cancel/` | Open | Cancel booking |
| POST | `/api/v1/bookings/{id}/confirm/` | Open | Confirm → triggers PDF + email |

### Tickets
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/api/v1/tickets/<pnr>/download/` | JWT (owner or staff) | Download PDF ticket |
| GET | `/api/v1/tickets/<pnr>/qr/` | JWT (owner or staff) | Get QR code PNG |

### Notifications
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/api/v1/notifications/` | JWT | Own notifications |
| PATCH | `/api/v1/notifications/{id}/read/` | JWT | Mark as read |
| POST | `/api/v1/notifications/read-all/` | JWT | Mark all as read |
| GET | `/api/v1/notifications/unread-count/` | JWT | Unread count |
| GET/POST/PUT/DELETE | `/api/v1/notification-templates/` | Admin | Manage templates |

---

## 9. Cross-Module File Dependency Map

```
bookings/tasks.py
    └── imports → notifications/services/notification_service.py (NotificationService.send)
    └── imports → tickets/services/ticket_service.py (TicketService.generate_and_save)
    └── imports → flights/tasks.py (refresh_flight_cache)

tickets/services/ticket_service.py
    └── imports → tickets/services/pdf_service.py (PDFService.generate_ticket_pdf)
    └── imports → tickets/services/qr_service.py (QRService.generate_qr_bytes)
    └── imports → bookings/models.py (Booking)

notifications/services/notification_service.py
    └── imports → notifications/tasks.py (send_notification_task)
    └── imports → notifications/models.py (Notification, NotificationTemplate)

notifications/tasks.py
    └── imports → notifications/services/email_service.py (EmailService.send_email)

bookings/serializers.py
    └── imports → flights/models.py (Flight, FareRule)
    └── imports → flights/serializers.py (FlightReadSerializer, FareRuleReadSerializer)
    └── imports → bookings/tasks.py (create_booking_audit_log)

bookings/views.py
    └── imports → bookings/tasks.py (send_booking_created_email, send_booking_confirmed_email, generate_ticket_artifact)
    └── imports → flights/tasks.py (refresh_flight_cache)
```

---

## 10. Soft Delete Design

All models extend `core.BaseModel` ([`core/models.py`](core/models.py)):

- `id` = `UUIDField(primary_key=True, default=uuid4)`
- `created_at`, `updated_at` = auto timestamps
- `is_deleted` = `BooleanField(default=False)`
- `deleted_at` = `DateTimeField(null=True)`
- `delete()` → sets `is_deleted=True`, `deleted_at=now()` — **no DB row removed**
- `restore()` → clears both fields
- `UserManager.get_queryset()` → always filters `is_deleted=False`
- All ViewSet base querysets include `.filter(is_deleted=False)`

---

## 11. Pending Work / Known Gaps

| Area | Current State | What's Needed |
|------|--------------|---------------|
| **Payments** | `payments/` app is an empty stub (`models.py` has 2 lines) | Stripe/Razorpay integration; webhook; update `booking.payment_status` after real gateway response |
| **Seat Allocation** | `Flight.allocate_seats()` method exists but is NOT called in booking create flow | Wire into `BookingCreateSerializer.create()` with `select_for_update()` for race-safe allocation |
| **Email Backend** | `console.EmailBackend` (stdout only) set in base settings | Switch to SMTP; uncomment SMTP block; set credentials via `.env` |
| **Email Verification** | `ACCOUNT_EMAIL_VERIFICATION` commented out | Enable mandatory verification before production |
| **Rate Limiting** | Throttle classes commented out in `REST_FRAMEWORK` settings | Enable per `anon`/`user`/`booking_creation`/`flight_search` rates |
| **Permissions** | Most ViewSets use `AllowAny` | Apply proper `IsAuthenticated` / `IsAdminUser` per endpoint |
| **`travel_core` app** | Empty stub | Absorb into `flights` or implement shared travel entities |
| **`operations` app** | Shell directory only | Add `import_routes.py`, `seed_users.py` management commands |
| **`common` app** | Dirs exist, no Python files | Add custom exception handlers, request logging middleware |
| **Tests** | Stubs in each app; real tests only in `notifications/tests.py` | Expand: booking flow, flight caching, auth |
| **`api/v1/urls.py`** | `travel_core` + `payments` includes commented out | Uncomment when apps are implemented |

---

## 12. Running the Project

```bash
# Development server
export DJANGO_SETTINGS_MODULE=config.settings.dev
python manage.py runserver

# Celery worker
celery -A config.celery worker -l info

# Celery beat scheduler
celery -A config.celery beat -l info

# Celery Flower monitoring UI (http://127.0.0.1:5555)
celery -A config.celery flower --port=5555

# Production via Gunicorn
export DJANGO_SETTINGS_MODULE=config.settings.prod
./gunicorn/start.sh

# Migrations
./scripts/migrate.sh

# Tests
./scripts/run_tests.sh
```

---

## 13. Infrastructure Stack

| Component | Technology |
|-----------|-----------|
| Web Server | Gunicorn 23.0 (WSGI) |
| Reverse Proxy | Nginx (`nginx/`) |
| Database | PostgreSQL (psycopg2-binary 2.9) |
| Cache | Redis via django-redis (DB 2) |
| Task Broker | Redis (DB 0) |
| Task Queue | Celery 5.5 |
| Task Result Backend | django_celery_results (PostgreSQL) |
| Beat Scheduler | django_celery_beat |
| PDF Generation | ReportLab 5.0 |
| QR Codes | qrcode 8.2 |
| Image Handling | Pillow 11.3 |
| Auth | dj-rest-auth 7 + django-allauth 65 + SimpleJWT 5.5 |
| Container | Docker (`docker/`) |

---

## 14. Key Design Decisions

1. **UUID primary keys** (`core.BaseModel`) — safe for external API exposure, avoids enumeration attacks.
2. **Soft delete** — `DELETE` requests never remove rows; data is restorable.
3. **Read/Write serializer split** — e.g., `FlightReadSerializer` / `FlightWriteSerializer` — clean response payloads + strict input validation.
4. **`transaction.on_commit()` for all Celery dispatches** — tasks fire only after DB transaction commits; prevents ghost tasks on rollback.
5. **`_fetch_booking_for_response()`** — explicit re-fetch with full `select_related` + `prefetch_related` collapses 8-10 lazy queries during serialization into 4.
6. **Cache-aside on flights** — reads check Redis first; Celery tasks warm cache after any mutation.
7. **`NotificationService` persistence-first** — `Notification` record is created synchronously; async task handles delivery → no notification lost even if task fails initially (retried).
