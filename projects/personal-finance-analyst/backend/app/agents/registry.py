from dataclasses import dataclass


@dataclass(frozen=True)
class AgentDefinition:
    name: str
    purpose: str
    key_inputs: list[str]
    outputs: list[str]


AGENT_REGISTRY: list[AgentDefinition] = [
    AgentDefinition(
        name="tax_analyst",
        purpose="Estimate federal/state tax, identify missing docs, prepare CPA questions.",
        key_inputs=["w2", "1099", "k1", "deductions", "filing_status", "dependents"],
        outputs=["tax_liability_estimate", "missing_data_flags", "tax_prep_summary"],
    ),
    AgentDefinition(
        name="crypto_analyst",
        purpose="Track gains/losses and detect unknown basis or taxable events.",
        key_inputs=["exchange_csv", "wallet_txns", "cost_basis_method"],
        outputs=["realized_unrealized_report", "basis_cleanup_report", "taxable_events"],
    ),
    AgentDefinition(
        name="rental_property_analyst",
        purpose="Calculate NOI, DSCR, cap rate, and deductible expense views.",
        key_inputs=["rent_roll", "mortgage", "taxes", "insurance", "repairs", "property_value"],
        outputs=["schedule_e_summary", "property_kpis", "deduction_flags"],
    ),
    AgentDefinition(
        name="personal_cfo",
        purpose="Track net worth, liquidity, burn rate, and strategic risks.",
        key_inputs=["assets", "liabilities", "income", "expenses", "goals"],
        outputs=["monthly_exec_summary", "risk_alerts", "cashflow_projection"],
    ),
    AgentDefinition(
        name="investment_analyst",
        purpose="Analyze allocation and risk across investment accounts.",
        key_inputs=["holdings", "market_data", "target_allocations"],
        outputs=["allocation_report", "risk_exposure_summary"],
    ),
    AgentDefinition(
        name="news_event_agent",
        purpose="Monitor policy/regulatory/macro events tied to portfolio exposure.",
        key_inputs=["news_feeds", "portfolio_exposure_map"],
        outputs=["event_timeline", "exposure_alerts"],
    ),
    AgentDefinition(
        name="document_intelligence",
        purpose="Extract structured financial data from uploaded files with traceability.",
        key_inputs=["pdfs", "csvs", "images"],
        outputs=["extracted_records", "inconsistency_flags", "source_links"],
    ),
]
