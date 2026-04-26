from pydantic import BaseModel, Field


class DashboardSummary(BaseModel):
    net_worth: float
    total_assets: float
    total_liabilities: float
    monthly_income: float
    monthly_expenses: float
    monthly_cash_flow: float
    tax_exposure_estimate: float
    alerts: list[str] = Field(default_factory=list)


class TaxSummary(BaseModel):
    w2_wages: float
    federal_withholding: float
    state_withholding: float
    estimated_taxable_income: float
    estimated_federal_tax: float
    estimated_state_tax: float
    warnings: list[str] = Field(default_factory=list)


class CryptoSummary(BaseModel):
    gross_proceeds: float
    realized_gain_loss: float
    unknown_basis_proceeds: float
    taxable_event_count: int
    warnings: list[str] = Field(default_factory=list)


class RentalSummary(BaseModel):
    mortgage_interest: float
    property_taxes: float
    insurance: float
    repairs: float
    rental_income: float | None
    noi_estimate: float | None
    warnings: list[str] = Field(default_factory=list)


class EventItem(BaseModel):
    date: str
    category: str
    title: str
    impact: str


class ChatResponse(BaseModel):
    answer: str
    follow_up_questions: list[str] = Field(default_factory=list)
    requires_user_confirmation: list[str] = Field(default_factory=list)
