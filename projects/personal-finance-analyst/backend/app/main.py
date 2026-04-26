from fastapi import FastAPI

from app.api.routes import router as api_router

app = FastAPI(
    title="AI Personal Financial Analyst API",
    version="0.1.0",
    description="Secure and auditable financial analysis API",
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api_router, prefix="/api/v1")
