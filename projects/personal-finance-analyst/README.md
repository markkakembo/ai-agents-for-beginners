# AI Personal Financial Analyst (MVP)

> **Purpose:** A secure, auditable financial intelligence layer that helps organize and analyze personal + business finances for CPA review. This is **not** a CPA replacement.

## Tech Stack

- **Frontend:** Next.js 14, TypeScript, Tailwind CSS, Recharts
- **Backend:** FastAPI (Python 3.11+)
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy + Alembic
- **Auth:** JWT with role-based access controls
- **Background Jobs:** APScheduler/Celery-ready interfaces
- **AI Layer:** OpenAI-compatible orchestration interface
- **Storage:** Encrypted document store abstraction

## Monorepo Layout

```text
projects/personal-finance-analyst/
├── backend/
│   └── app/
│       ├── agents/
│       ├── api/
│       ├── core/
│       ├── db/
│       ├── jobs/
│       ├── models/
│       ├── schemas/
│       ├── services/
│       └── main.py
├── frontend/
│   └── src/
│       ├── app/
│       ├── components/
│       └── lib/
├── database/
│   └── schema.sql
├── seeds/
│   └── baseline_seed.sql
└── docs/
    ├── architecture.md
    ├── api-routes.md
    ├── security-notes.md
    └── roadmap.md
```

## MVP Features Included

- Manual data entry scaffolds
- CSV upload endpoint scaffolds
- Document upload endpoint scaffold
- Dashboard summary endpoint
- Tax summary endpoint
- Crypto summary endpoint
- Rental summary endpoint
- AI analyst chat endpoint scaffold
- Event timeline endpoint scaffold
- Report export endpoint scaffold (CSV/PDF placeholder)

## Setup (Local)

### 1) Backend

```bash
cd projects/personal-finance-analyst/backend
python -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn sqlalchemy pydantic python-jose[cryptography]
uvicorn app.main:app --reload
```

### 2) Frontend

```bash
cd projects/personal-finance-analyst/frontend
npm install
npm run dev
```

### 3) Database

```bash
# PostgreSQL assumed running
psql "$DATABASE_URL" -f projects/personal-finance-analyst/database/schema.sql
psql "$DATABASE_URL" -f projects/personal-finance-analyst/seeds/baseline_seed.sql
```

## Seeded Baseline Data

The seed script includes your provided baseline values and marks unknown or incomplete values as explicit placeholders requiring confirmation:

- W-2 wages: `72823.94`
- Federal withholding: `8313.72`
- NY withholding: `3548.00` (approximate)
- Coinbase gross proceeds: `9982.56`
- Known realized crypto loss: `649.56`
- Unknown-basis proceeds: `2993.63` (flagged)
- Rental mortgage interest: `26300.76`
- FHA mortgage insurance: `1961.46`
- Escrowed property taxes: `8858.56`
- Medical/dental expenses: `12000.00` (approximate)

## Missing Inputs Requiring Confirmation

- Filing status
- Dependents
- Rental income
- Mortgage principal balance
- Property value
- Bank and brokerage account balances
- Retirement balances
- Complete crypto transaction CSVs and wallet addresses
- MAKS Enterprises full revenue/expense ledger
- 2025/2026 tax documents

## Security Highlights

- Sensitive fields encrypted-at-rest (app-layer hook + DB encryption strategy)
- No full SSN/account numbers exposed in views
- Immutable audit logs for critical data changes
- Dual-confirmation workflow before destructive updates
- Raw documents separated from extracted records with source traceability

## Next Steps

See:
- `docs/architecture.md`
- `docs/api-routes.md`
- `docs/security-notes.md`
- `docs/roadmap.md`
