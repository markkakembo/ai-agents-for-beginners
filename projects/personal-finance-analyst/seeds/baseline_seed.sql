-- Baseline seed values (MVP)
-- Note: unknown facts are intentionally represented as NULL or flagged in notes.

INSERT INTO users (id, email, password_hash, role)
VALUES (
  '11111111-1111-1111-1111-111111111111',
  'owner@example.com',
  'REPLACE_ME',
  'owner'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO income_entries (
  id, user_id, income_type, source_name, gross_amount,
  tax_withheld_federal, tax_withheld_state, tax_year
) VALUES (
  '22222222-2222-2222-2222-222222222221',
  '11111111-1111-1111-1111-111111111111',
  'w2',
  'Primary Employer',
  72823.94,
  8313.72,
  3548.00,
  2025
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO crypto_transactions (
  id, user_id, tx_type, asset_symbol, quantity, gross_proceeds,
  cost_basis, gain_loss, basis_known, occurred_at
) VALUES
(
  '33333333-3333-3333-3333-333333333331',
  '11111111-1111-1111-1111-111111111111',
  'sell',
  'MIXED',
  1.0,
  9982.56,
  10632.12,
  -649.56,
  TRUE,
  '2025-12-31T00:00:00Z'
),
(
  '33333333-3333-3333-3333-333333333332',
  '11111111-1111-1111-1111-111111111111',
  'sell',
  'UNKNOWN_BASIS',
  1.0,
  2993.63,
  NULL,
  NULL,
  FALSE,
  '2025-12-31T00:00:00Z'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO rental_properties (
  id, user_id, property_name, state
) VALUES (
  '44444444-4444-4444-4444-444444444441',
  '11111111-1111-1111-1111-111111111111',
  'Primary Rental',
  'NY'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO rental_entries (
  id, property_id, user_id, entry_type, category, amount, tax_year
) VALUES
(
  '55555555-5555-5555-5555-555555555551',
  '44444444-4444-4444-4444-444444444441',
  '11111111-1111-1111-1111-111111111111',
  'expense',
  'mortgage_interest',
  26300.76,
  2025
),
(
  '55555555-5555-5555-5555-555555555552',
  '44444444-4444-4444-4444-444444444441',
  '11111111-1111-1111-1111-111111111111',
  'expense',
  'fha_mortgage_insurance',
  1961.46,
  2025
),
(
  '55555555-5555-5555-5555-555555555553',
  '44444444-4444-4444-4444-444444444441',
  '11111111-1111-1111-1111-111111111111',
  'expense',
  'property_tax_escrow',
  8858.56,
  2025
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO expense_entries (
  id, user_id, expense_type, category, amount, tax_year, deductible
) VALUES (
  '66666666-6666-6666-6666-666666666661',
  '11111111-1111-1111-1111-111111111111',
  'medical',
  'medical_dental_health',
  12000.00,
  2025,
  TRUE
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO business_entities (
  id, user_id, legal_name, ein_masked, entity_type, tax_treatment, filing_form
) VALUES (
  '77777777-7777-7777-7777-777777777771',
  '11111111-1111-1111-1111-111111111111',
  'MAKS ENTERPRISES LLC',
  '41-XXX7505',
  'llc',
  'partnership',
  '1065'
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO historical_financial_events (
  id, user_id, event_date, category, title, narrative, impact_level
) VALUES (
  '88888888-8888-8888-8888-888888888881',
  '11111111-1111-1111-1111-111111111111',
  '2026-04-26',
  'setup',
  'Initial baseline seeded',
  'Records loaded with placeholders for filing status, dependents, rental income, balances, and wallet details.',
  'info'
)
ON CONFLICT (id) DO NOTHING;
