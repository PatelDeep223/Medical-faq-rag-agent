# Medical Appointment Scheduling Agent

An intelligent conversational AI agent that helps patients schedule medical appointments through Calendly integration. The agent understands available time slots, asks relevant questions, answers FAQs using RAG (Retrieval-Augmented Generation), and handles scheduling intelligently.

## Features

- **Intelligent Conversation Flow**: Natural, empathetic conversation that understands patient needs
- **Calendly Integration**: Fetches available time slots and creates appointments dynamically
- **RAG-based FAQ System**: Answers frequently asked questions using vector search
- **Context Switching**: Seamlessly switches between scheduling and FAQ answering
- **Smart Slot Recommendations**: Suggests optimal appointment times based on preferences
- **Multiple Appointment Types**: Consultations, follow-ups, physical exams, specialist visits
- **JWT Authentication**: Token-based API security with configurable toggle
- **Redis Sessions**: Persistent conversation state across restarts
- **Rate Limiting**: Sliding window rate limiter to prevent API abuse
- **Structured Logging**: JSON-formatted logs in production, human-readable in dev
- **Docker Support**: Full containerization with docker-compose
- **Database Migrations**: Alembic-managed schema evolution
- **80 Unit Tests**: Comprehensive test coverage across all modules

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | FastAPI (Python 3.10+) |
| **LLM** | OpenAI GPT-4 Turbo (configurable) |
| **Vector DB** | ChromaDB with OpenAI / sentence-transformer embeddings |
| **Calendar** | Calendly API (with mock fallback for development) |
| **Database** | MySQL (with SQLite fallback) |
| **Sessions** | Redis (with in-memory fallback) |
| **Auth** | JWT via python-jose + passlib/bcrypt |
| **Migrations** | Alembic |
| **Container** | Docker + docker-compose |

## Quick Start

### Prerequisites

- Python 3.10+
- pip
- (Optional) Redis, MySQL, Docker

### 1. Clone and setup

```bash
git clone <repository-url>
cd appointment-scheduling-agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your keys:

```env
# Required
OPENAI_API_KEY=your_openai_api_key

# Optional - leave empty to use mock Calendly
CALENDLY_API_KEY=your_calendly_api_key
CALENDLY_USER_URL=https://calendly.com/your-username

# Auth - set false for development
AUTH_ENABLED=false
```

### 3. Run

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API is available at `http://localhost:8000`. Docs at `/docs` (Swagger) or `/redoc`.

### Docker (alternative)

```bash
docker-compose up --build
```

This starts backend + Redis + MySQL with health checks.

## Project Structure

```
appointment-scheduling-agent/
├── backend/
│   ├── main.py                    # FastAPI app, routes, lifespan
│   ├── database.py                # SQLAlchemy config (MySQL/SQLite)
│   ├── core/                      # Infrastructure (Phase 1)
│   │   ├── auth.py                # JWT creation/validation
│   │   ├── rate_limiter.py        # Sliding window rate limiter
│   │   ├── redis_client.py        # Async Redis connection
│   │   ├── session_store.py       # Redis-backed session storage
│   │   └── logging_config.py      # Structured JSON logging
│   ├── agent/                     # Scheduling agent (Phase 2 split)
│   │   ├── scheduling_agent.py    # Conversation orchestrator
│   │   ├── intent_detector.py     # Intent classification (8 functions)
│   │   ├── date_parser.py         # Date/time/contact extraction (10 functions)
│   │   ├── response_generator.py  # LLM response wrapper
│   │   ├── prompts.py             # System prompts and templates
│   │   └── llm_service.py         # OpenAI API wrapper
│   ├── api/                       # API layer (Phase 2 split)
│   │   ├── calendly_integration.py # Calendly client (interface + real API)
│   │   ├── mock_client.py         # Mock Calendly for development
│   │   ├── webhook_handler.py     # Webhook processing
│   │   ├── auth_routes.py         # POST /api/auth/token
│   │   ├── bookings.py            # Booking CRUD endpoints
│   │   └── chat.py                # Chat handler
│   ├── rag/                       # FAQ retrieval
│   │   ├── faq_rag.py             # FAQ retriever with ChromaDB
│   │   ├── embeddings.py          # OpenAI / sentence-transformer embeddings
│   │   └── vector_store.py        # ChromaDB wrapper
│   ├── tools/                     # Agent tools
│   │   ├── availability_tool.py   # Slot availability checker
│   │   └── booking_tool.py        # Booking management
│   ├── models/                    # Data models
│   │   ├── booking.py             # SQLAlchemy Booking model
│   │   └── schemas.py             # Pydantic request/response schemas
│   └── services/                  # Business logic
│       ├── booking_service.py     # DB-backed booking operations
│       └── in_memory_booking_service.py
├── alembic/                       # Database migrations
│   └── versions/
│       └── 001_initial_bookings_table.py
├── data/
│   └── clinic_info.json           # FAQ knowledge base
├── tests/
│   ├── test_intent_detector.py    # 22 tests
│   ├── test_date_parser.py        # 25 tests
│   ├── test_core.py               # 17 tests (auth, sessions, rate limiter)
│   ├── test_mock_client.py        # 13 tests (mock, webhook, integration)
│   └── test_agent.py              # 3 tests (basic agent)
├── Dockerfile
├── docker-compose.yml
├── alembic.ini
└── requirements.txt
```

## API Endpoints

### Public (no auth)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check |
| GET | `/api/availability?date=YYYY-MM-DD&appointment_type=consultation` | Available slots |
| GET | `/api/faq/search?query=insurance` | FAQ search |
| POST | `/api/calendly/webhook` | Calendly webhook receiver |

### Authenticated (JWT required when `AUTH_ENABLED=true`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/token` | Login, get JWT token |
| POST | `/api/chat` | Conversational chat (rate limited) |
| POST | `/api/book` | Direct booking |
| GET | `/api/appointments/{id}` | Get appointment details |
| DELETE | `/api/appointments/{id}` | Cancel appointment |
| POST | `/api/appointments/{id}/sync` | Sync pending booking with Calendly |
| GET | `/api/calendly/test` | Calendly connectivity diagnostic |

### Authentication Usage

```bash
# Get a token
curl -X POST http://localhost:8000/api/auth/token \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"your_password"}'

# Use the token
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"message":"I need an appointment","session_id":"user-123"}'
```

## Conversation Flow

```
greeting → collecting_reason → collecting_time_preference → checking_availability
                                                                   │
                                                            selecting_slot
                                                                   │
                                                          confirming_slot
                                                                   │
                                                     collecting_patient_info
                                                                   │
                                                            CONFIRMED

At any point: FAQ questions → answers → returns to booking flow
Also supports: cancelling_booking, rescheduling_booking
```

### Appointment Types

| Type | Duration | Cost Estimate |
|------|----------|---------------|
| General Consultation | 30 min | $150-200 |
| Follow-up | 15 min | $75-100 |
| Physical Exam | 45 min | $200-300 |
| Specialist Consultation | 60 min | $250-400 |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | - | OpenAI API key (required) |
| `CALENDLY_API_KEY` | - | Calendly token (optional, uses mock if empty) |
| `CALENDLY_USER_URL` | - | Calendly profile URL |
| `AUTH_ENABLED` | `true` | Enable/disable JWT authentication |
| `JWT_SECRET_KEY` | - | Secret for signing JWTs |
| `ADMIN_USERNAME` | `admin` | Admin login username |
| `ADMIN_PASSWORD_HASH` | - | Bcrypt hash of admin password |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `SESSION_TTL_SECONDS` | `86400` | Session expiry (24h) |
| `RATE_LIMIT_CHAT_RPM` | `30` | Max chat requests per minute |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed CORS origins (comma-separated) |
| `DB_HOST` | `127.0.0.1` | MySQL host |
| `DB_PORT` | `3306` | MySQL port |
| `DB_USER` | `root` | MySQL user |
| `DB_PASSWORD` | - | MySQL password |
| `DB_NAME` | `appointments_db` | MySQL database name |
| `LOG_LEVEL` | `INFO` | Logging level |
| `DEBUG` | `false` | Enable human-readable logs |

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run specific test file
python -m pytest tests/test_intent_detector.py -v

# Run with coverage
python -m pytest tests/ --cov=backend
```

**80 tests** covering:
- Intent detection (rejection, cancellation, scheduling, FAQ)
- Date/time parsing (12h/24h, relative dates, contact extraction)
- Auth (JWT create/decode, password hashing)
- Rate limiting (sliding window, per-user limits)
- Session store (CRUD, history cap, Redis fallback)
- Mock Calendly (availability, booking, cancellation)
- Webhook handler (event dispatch, status tracking)

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Import errors | `pip install -r requirements.txt` |
| Vector DB errors | Delete `./data/vectordb/` and restart |
| OpenAI API errors | Check API key and credits |
| Port in use | Change `BACKEND_PORT` in `.env` |
| Redis not available | App falls back to in-memory automatically |
| MySQL not available | App falls back to SQLite automatically |
| Auth issues | Set `AUTH_ENABLED=false` in `.env` for development |

## Database Migrations

```bash
# Run migrations
python -m alembic upgrade head

# Create new migration
python -m alembic revision --autogenerate -m "description"

# Check current version
python -m alembic current
```
