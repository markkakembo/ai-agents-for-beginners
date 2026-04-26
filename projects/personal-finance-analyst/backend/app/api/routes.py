from fastapi import APIRouter

from app.schemas.responses import (
    DashboardSummary,
    EventItem,
    RentalSummary,
    TaxSummary,
    CryptoSummary,
    ChatResponse,
)
from app.services.summary_service import SummaryService
from app.services.chat_service import ChatService

router = APIRouter()


@router.get("/dashboard", response_model=DashboardSummary)
def get_dashboard() -> DashboardSummary:
    return SummaryService.dashboard_summary()


@router.get("/tax/summary", response_model=TaxSummary)
def get_tax_summary() -> TaxSummary:
    return SummaryService.tax_summary()


@router.get("/crypto/summary", response_model=CryptoSummary)
def get_crypto_summary() -> CryptoSummary:
    return SummaryService.crypto_summary()


@router.get("/rental/summary", response_model=RentalSummary)
def get_rental_summary() -> RentalSummary:
    return SummaryService.rental_summary()


@router.get("/events/timeline", response_model=list[EventItem])
def get_event_timeline() -> list[EventItem]:
    return SummaryService.event_timeline()


@router.post("/ai/chat", response_model=ChatResponse)
def ai_chat(prompt: str) -> ChatResponse:
    return ChatService.respond(prompt)
