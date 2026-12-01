# DabbaDrop — 3-City Food Rescue Platform

Strictly geo-fenced food rescue connecting surplus donors, restaurants, and verified NGOs across **Dehradun (`248xxx`)**, **Chandigarh (`160xxx`)**, and **Bangalore (`560xxx`)**.

## Architecture

- **Frontend:** React 18 (Vite) + Tailwind CSS + Leaflet.js (OpenStreetMap) + Chart.js
- **Backend:** FastAPI + SQLAlchemy 2.0 Async (`aiosqlite` for local offline demos, swappable to `asyncpg` PostgreSQL via `DATABASE_URL`) + Alembic + Pydantic v2
- **Trust & Security:** `Pillow` EXIF/GPS photo verification, `PyJWT` + `bcrypt` RBAC, `cryptography` UIDAI Offline e-KYC XML signature verification, atomic claiming (`BEGIN IMMEDIATE` / `SELECT ... FOR UPDATE`), 4-digit OTP handover, and 3-strike auto-suspension.

## Quick Start

### 1. Backend
```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/python -m src.seed
.venv/bin/uvicorn src.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm run dev
```

Open `http://localhost:5173`.

### 3. Run Contract Tests
```bash
cd backend
.venv/bin/pytest -v
```

### 4. Production / Docker Stack (Postgres + Redis + S3/MinIO)
```bash
docker compose up --build
```
See [backend/.env.example](backend/.env.example) for `APP_ENV=production`, `DATABASE_URL` (`postgresql+asyncpg://...`), `REDIS_URL`, `STORAGE_BACKEND=s3` (Cloudflare R2 / AWS S3), and `CORS_ORIGINS`.
