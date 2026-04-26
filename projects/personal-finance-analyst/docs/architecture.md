# Architecture

## High-Level Components

1. **Frontend (Next.js/TypeScript)**
   - Executive dashboard and domain centers (Tax, Crypto, Rental, Business, Documents)
   - AI analyst chat panel
   - Event timeline and report export views

2. **Backend (FastAPI)**
   - Domain APIs for summaries, ingestion, reports, and AI chat
   - Agent orchestration layer routing tasks to specialized agents
   - Validation + audit middleware for traceability

3. **PostgreSQL**
   - Normalized financial schema
   - Event + audit history
   - AI task metadata and structured outputs

4. **Document Storage**
   - Encrypted storage for source docs
   - Document parsing outputs stored separately from raw uploads

5. **Background Jobs**
   - Scheduled imports (Plaid/Coinbase/wallets)
   - Event/news monitoring and alert generation
   - Periodic report generation

## Data Flow (MVP)

1. User uploads document/CSV or enters data manually.
2. Document Intelligence agent extracts structured records.
3. Records are validated and linked to source document IDs.
4. Specialist agents compute summaries/flags.
5. Dashboard + reports expose explainable, auditable outputs.

## Agent Orchestration Pattern

- **Coordinator** receives user prompt or scheduled task.
- **Router** maps task to one or more specialist agents.
- **Policy Guardrails** enforce: no hidden assumptions; missing data must be explicit.
- **Result Composer** assembles final answer + required confirmations.
