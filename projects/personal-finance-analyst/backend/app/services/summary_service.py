from app.schemas.responses import (
    DashboardSummary,
    TaxSummary,
    CryptoSummary,
    RentalSummary,
    EventItem,
)


class SummaryService:
    """Service backed by seeded MVP values until DB integration is wired."""

    @staticmethod
    def dashboard_summary() -> DashboardSummary:
        monthly_income = 72823.94 / 12
        monthly_expenses = (26300.76 + 1961.46 + 8858.56 + 12000.0) / 12
        return DashboardSummary(
            net_worth=0.0,
            total_assets=0.0,
            total_liabilities=0.0,
            monthly_income=round(monthly_income, 2),
            monthly_expenses=round(monthly_expenses, 2),
            monthly_cash_flow=round(monthly_income - monthly_expenses, 2),
            tax_exposure_estimate=0.0,
            alerts=[
                "Missing filing status and dependents; tax estimate incomplete.",
                "Unknown crypto basis found; cleanup required before final tax filing.",
                "Rental income not provided; NOI/DSCR cannot be finalized.",
            ],
        )

    @staticmethod
    def tax_summary() -> TaxSummary:
        return TaxSummary(
            w2_wages=72823.94,
            federal_withholding=8313.72,
            state_withholding=3548.0,
            estimated_taxable_income=0.0,
            estimated_federal_tax=0.0,
            estimated_state_tax=0.0,
            warnings=[
                "Filing status missing.",
                "Dependents missing.",
                "Complete 1099/K-1 data not yet loaded.",
            ],
        )

    @staticmethod
    def crypto_summary() -> CryptoSummary:
        return CryptoSummary(
            gross_proceeds=9982.56,
            realized_gain_loss=-649.56,
            unknown_basis_proceeds=2993.63,
            taxable_event_count=0,
            warnings=[
                "Some disposals have unknown cost basis.",
                "Upload full Coinbase and wallet CSV exports for definitive calculations.",
            ],
        )

    @staticmethod
    def rental_summary() -> RentalSummary:
        return RentalSummary(
            mortgage_interest=26300.76,
            property_taxes=8858.56,
            insurance=1961.46,
            repairs=0.0,
            rental_income=None,
            noi_estimate=None,
            warnings=[
                "Rental income missing.",
                "Property value and loan balance missing for cap rate/DSCR calculations.",
            ],
        )

    @staticmethod
    def event_timeline() -> list[EventItem]:
        return [
            EventItem(
                date="2026-04-26",
                category="setup",
                title="MVP baseline seeded",
                impact="Initial financial records loaded with placeholders for unknown facts.",
            )
        ]
