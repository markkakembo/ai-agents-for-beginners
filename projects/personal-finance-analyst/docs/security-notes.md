# Security Notes

## Core Principles
- Principle of least privilege for roles and API scopes.
- Encrypt sensitive financial data at rest and in transit.
- Maintain immutable audit trails for all critical mutations.
- Preserve source traceability from computed outputs back to raw docs.

## Controls Included in MVP Design

1. **PII Masking**
   - Store masked account identifiers.
   - Never expose full SSN/account numbers in UI/API responses.

2. **Audit Logging**
   - Every create/update/delete operation writes before/after snapshots.
   - Include actor, trace ID, and timestamp.

3. **Destructive Action Safeguards**
   - Require explicit confirmation before deletes/overwrites.
   - Soft-delete strategy recommended for financial records.

4. **Document Segmentation**
   - Raw source documents separated from extracted records.
   - Parsed fields reference source document IDs and confidence metadata.

5. **Validation + Explainability**
   - Missing facts remain NULL/placeholder until user confirmation.
   - Agent outputs include assumptions and confidence hints.

## Production Hardening (Next)
- KMS-backed key rotation.
- Row-level security in PostgreSQL.
- WAF + API rate limiting + anomaly detection.
- SOC2-aligned logging retention and tamper evidence.
