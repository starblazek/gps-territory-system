from fastapi import FastAPI
from app.routers import tracks_router, territories_router, territory_analysis_router, territory_list_router

app = FastAPI(
    title="Territory System API",
    description="Backend API for gamified virtual territory management based on spatio-temporal data",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Health check endpoint to verify backend status."""
    return {"status": "ok"}


app.include_router(tracks_router)
app.include_router(territories_router)
app.include_router(territory_analysis_router)
app.include_router(territory_list_router)
