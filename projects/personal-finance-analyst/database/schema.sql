-- AI Personal Financial Analyst - PostgreSQL schema (MVP)

CREATE TABLE IF NOT EXISTS users (
  id UUID PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'owner',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS accounts (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  account_type TEXT NOT NULL,
  provider_name TEXT,
  display_name TEXT NOT NULL,
  currency TEXT NOT NULL DEFAULT 'USD',
  masked_account_number TEXT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS assets (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  account_id UUID REFERENCES accounts(id),
  category TEXT NOT NULL,
  name TEXT NOT NULL,
  value_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
  valuation_date DATE NOT NULL,
  source_document_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS liabilities (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  account_id UUID REFERENCES accounts(id),
  category TEXT NOT NULL,
  lender_name TEXT,
  balance_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
  interest_rate NUMERIC(8,4),
  due_date DATE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS income_entries (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  income_type TEXT NOT NULL,
  source_name TEXT NOT NULL,
  gross_amount NUMERIC(18,2) NOT NULL,
  tax_withheld_federal NUMERIC(18,2) NOT NULL DEFAULT 0,
  tax_withheld_state NUMERIC(18,2) NOT NULL DEFAULT 0,
  period_start DATE,
  period_end DATE,
  tax_year INT,
  source_document_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS expense_entries (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  expense_type TEXT NOT NULL,
  category TEXT NOT NULL,
  amount NUMERIC(18,2) NOT NULL,
  incurred_on DATE,
  tax_year INT,
  deductible BOOLEAN NOT NULL DEFAULT FALSE,
  capitalization_candidate BOOLEAN NOT NULL DEFAULT FALSE,
  source_document_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS investments (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  account_id UUID REFERENCES accounts(id),
  symbol TEXT,
  investment_type TEXT NOT NULL,
  quantity NUMERIC(28,10),
  cost_basis_total NUMERIC(18,2),
  market_value NUMERIC(18,2),
  valuation_date DATE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS wallet_addresses (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  label TEXT,
  is_exchange_wallet BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(user_id, chain, address)
);

CREATE TABLE IF NOT EXISTS crypto_transactions (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  account_id UUID REFERENCES accounts(id),
  wallet_address_id UUID REFERENCES wallet_addresses(id),
  tx_hash TEXT,
  tx_type TEXT NOT NULL,
  asset_symbol TEXT NOT NULL,
  quantity NUMERIC(28,10) NOT NULL,
  gross_proceeds NUMERIC(18,2),
  cost_basis NUMERIC(18,2),
  gain_loss NUMERIC(18,2),
  basis_known BOOLEAN NOT NULL DEFAULT TRUE,
  occurred_at TIMESTAMPTZ NOT NULL,
  source_document_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rental_properties (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  property_name TEXT NOT NULL,
  address_line1 TEXT,
  city TEXT,
  state TEXT,
  postal_code TEXT,
  purchase_price NUMERIC(18,2),
  property_value NUMERIC(18,2),
  mortgage_balance NUMERIC(18,2),
  placed_in_service_date DATE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rental_entries (
  id UUID PRIMARY KEY,
  property_id UUID NOT NULL REFERENCES rental_properties(id),
  user_id UUID NOT NULL REFERENCES users(id),
  entry_type TEXT NOT NULL,
  category TEXT NOT NULL,
  amount NUMERIC(18,2) NOT NULL,
  incurred_on DATE,
  tax_year INT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS business_entities (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  legal_name TEXT NOT NULL,
  ein_masked TEXT,
  entity_type TEXT NOT NULL,
  tax_treatment TEXT NOT NULL,
  filing_form TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tax_documents (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  document_type TEXT NOT NULL,
  tax_year INT,
  storage_uri TEXT NOT NULL,
  checksum_sha256 TEXT,
  uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  parsed_status TEXT NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS tax_deductions (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  tax_year INT NOT NULL,
  deduction_type TEXT NOT NULL,
  amount NUMERIC(18,2) NOT NULL,
  confidence_score NUMERIC(5,2) NOT NULL DEFAULT 0,
  source_document_id UUID REFERENCES tax_documents(id),
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS estimated_taxes (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  tax_year INT NOT NULL,
  jurisdiction TEXT NOT NULL,
  estimated_amount NUMERIC(18,2) NOT NULL,
  paid_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
  due_date DATE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS historical_financial_events (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  event_date DATE NOT NULL,
  category TEXT NOT NULL,
  title TEXT NOT NULL,
  narrative TEXT,
  impact_level TEXT NOT NULL DEFAULT 'info',
  related_asset_symbol TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_agent_tasks (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id),
  agent_name TEXT NOT NULL,
  task_type TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued',
  input_payload JSONB NOT NULL,
  output_payload JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  actor_type TEXT NOT NULL,
  actor_id TEXT,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  before_state JSONB,
  after_state JSONB,
  trace_id TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
