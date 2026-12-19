# Product Authentication API

Multi-tenant B2B SaaS API for product authentication via QR codes. Companies enroll product batches; each physical unit gets a unique, cryptographically-signed code printed as a QR on the label. Consumers scan the QR and get instant authenticity verification.

## Quick Start

```bash
docker compose up --build
# API: http://localhost:8000
# Admin Panel: http://localhost:8000/
# Scan Page: http://localhost:8000/scan/{code}
# API Docs: http://localhost:8000/docs
```

## How It Works

### 1. Admin creates a product and batch
- Log into the **Admin Panel** at `http://localhost:8000/`
- Create a product (name, SKU, category)
- Create a batch (select product, batch number, date, quantity)
- Download a **ZIP file** containing:
  - `codes.csv` — all plaintext codes (for print vendor)
  - Individual QR code PNG images (one per unit)
- **Codes are only downloadable once at creation time** — never stored in plaintext

### 2. Print vendor labels
- Use the QR images from the ZIP to print product labels
- Each QR encodes a URL like: `http://yourdomain.com/scan/{CODE}`

### 3. Consumer scans and verifies
- Consumer scans the QR with their phone camera
- Opens the **scan page** which auto-submits the code
- Gets instant result:
  - **Genuine** — shows product name, SKU, batch info
  - **Already Used** — shows when it was first scanned
  - **Invalid** — code not recognized

### No manual key entry required
The QR encodes the full verification URL. The scan page automatically extracts the code from the URL and calls the `/verify` endpoint. Zero friction for the consumer.

## Endpoints

### Web Pages

| URL | Description |
|---|---|
| `GET /` | Admin Panel (login with API key) |
| `GET /scan/{code}` | Consumer scan page (auto-verifies) |
| `GET /health` | Health check |

### Admin API (authenticated via `X-API-Key`)

```bash
# Create product
curl -X POST http://localhost:8000/admin/products \
  -H "Content-Type: application/json" \
  -H "X-API-Key: admin-secret-key-change-me" \
  -d '{"name": "Premium Widget", "sku": "PW-001", "category": "Electronics"}'

# Create batch (returns ZIP with CSV + QR images)
curl -X POST http://localhost:8000/admin/batches \
  -H "Content-Type: application/json" \
  -H "X-API-Key: admin-secret-key-change-me" \
  -d '{"product_id": "<uuid>", "batch_number": "BATCH-001", "manufacture_date": "2026-01-15", "quantity": 100}' \
  -o batch_001.zip

# List products
curl http://localhost:8000/admin/products \
  -H "X-API-Key: admin-secret-key-change-me"

# List batches
curl http://localhost:8000/admin/batches \
  -H "X-API-Key: admin-secret-key-change-me"

# Batch stats
curl http://localhost:8000/admin/batches/<batch-id>/stats \
  -H "X-API-Key: admin-secret-key-change-me"
```

### Public API

```bash
# Verify a code
curl -X POST http://localhost:8000/verify \
  -H "Content-Type: application/json" \
  -d '{"code": "ACME.aB3xK9mNpQ2r"}'
```

Response (genuine):
```json
{
  "result": "genuine",
  "product": {"name": "Premium Widget", "sku": "PW-001", "category": "Electronics"},
  "batch": {"batch_number": "BATCH-001", "manufacture_date": "2026-01-15"}
}
```

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/authenticator` | PostgreSQL connection |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `RATE_LIMIT_PER_MINUTE` | `20` | Max verify requests per IP per minute |
| `BOOTSTRAP_ADMIN_API_KEY` | `admin-secret-key-change-me` | API key for default tenant |
| `BOOTSTRAP_TENANT_NAME` | `Default Tenant` | Default tenant name |
| `BOOTSTRAP_TENANT_PREFIX` | `ACME` | Code prefix for default tenant |

## Architecture

```
Consumer scans QR
       │
       ▼
  /scan/{code}  ──── auto-submits ────►  POST /verify
       │                                       │
       │                               atomic UPDATE
       │                               WHERE status='unused'
       │                                       │
       ▼                                       ▼
  Shows result                    genuine / already_used / invalid
```

### Security
- Codes are SHA-256 hashed in DB (plaintext never stored)
- HMAC-SHA256 per-tenant signing prevents forgery
- Atomic DB operation prevents double-scan race conditions
- bcrypt-hashed API keys
- Rate limiting on public endpoint
- Structured logging without PII

## Running Tests

```bash
docker compose exec api pytest tests/ -v
```

## test

```
POST /verify HTTP/1.1
Host: 127.0.0.1:8000
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:153.0) Gecko/20100101 Firefox/153.0
Accept: */*
Accept-Language: en-US,en;q=0.9
Accept-Encoding: gzip, deflate
Referer: http://127.0.0.1:8000/scan/dksgbuidsafw
Content-Type: application/json
Content-Length: 24
Origin: http://127.0.0.1:8000
Connection: close
Priority: u=4

{"code":"dksgbuidgsafw"}

```

## Project Structure

```
authenticator/
├── app/
│   ├── main.py                 # FastAPI app, static files, routes
│   ├── config.py               # Pydantic Settings
│   ├── database.py             # SQLAlchemy async engine
│   ├── models/                 # 5 SQLAlchemy models
│   ├── schemas/                # Pydantic schemas
│   ├── api/
│   │   ├── deps.py             # Auth + rate limiting dependencies
│   │   ├── admin/products.py   # Admin endpoints
│   │   └── public/verify.py    # Public verify endpoint
│   └── services/               # Business logic
├── static/
│   ├── admin.html              # Admin panel UI
│   └── scan.html               # Consumer scan page
├── alembic/                    # Database migrations
├── tests/                      # pytest test suite
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```
