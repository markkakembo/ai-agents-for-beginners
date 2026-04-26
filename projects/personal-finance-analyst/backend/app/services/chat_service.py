from app.schemas.responses import ChatResponse


class ChatService:
    """OpenAI-compatible orchestration placeholder.

    Replace with a tool-using agent runtime that dispatches to tax, crypto,
    rental, and CFO sub-agents with retrieval over uploaded documents.
    """

    @staticmethod
    def respond(prompt: str) -> ChatResponse:
        normalized = prompt.lower().strip()

        if "tax" in normalized:
            answer = (
                "I can provide a preliminary tax view, but filing status, dependents, "
                "and complete 1099/K-1 data are still required for a trustworthy estimate."
            )
        elif "crypto" in normalized:
            answer = (
                "I found unknown cost basis proceeds. Upload complete exchange and wallet "
                "transactions so I can produce an auditable gains/losses report."
            )
        else:
            answer = (
                "I can help analyze net worth, taxes, rental performance, and crypto activity. "
                "I will flag every missing assumption for your confirmation."
            )

        return ChatResponse(
            answer=answer,
            follow_up_questions=[
                "What is your filing status for tax year 2025?",
                "Do you have dependents?",
                "What was total rental income for the year?",
            ],
            requires_user_confirmation=[
                "Approximate NY withholding currently stored as 3548.00",
                "Medical expense currently stored as 12000.00 (approximate)",
            ],
        )
