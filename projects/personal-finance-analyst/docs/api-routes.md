# API Routes (MVP)

## Health
- `GET /health` - service liveness

## Dashboard + Summaries
- `GET /api/v1/dashboard`
- `GET /api/v1/tax/summary`
- `GET /api/v1/crypto/summary`
- `GET /api/v1/rental/summary`
- `GET /api/v1/events/timeline`

## AI
- `POST /api/v1/ai/chat?prompt=...`

## Planned Ingestion Endpoints
- `POST /api/v1/upload/document`
- `POST /api/v1/upload/csv`
- `POST /api/v1/connections/plaid/sync`
- `POST /api/v1/connections/coinbase/sync`
- `POST /api/v1/connections/wallet/import`

## Planned Reporting Endpoints
- `GET /api/v1/reports/monthly-summary`
- `GET /api/v1/reports/annual-tax-package`
- `GET /api/v1/reports/crypto-basis-cleanup`
- `GET /api/v1/reports/rental-schedule-e`
- `GET /api/v1/reports/business-1065-checklist`
