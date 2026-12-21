from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import (
    tracks_router,
    territories_router,
    territory_analysis_router,
    territory_list_router,
    events_router,
)
from app.routers.geojson import router as geojson_router

app = FastAPI(
    title="Territory System API",
    description="Backend API for gamified virtual territory management based on spatio-temporal data",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Health check endpoint to verify backend status."""
    return {"status": "ok"}


app.include_router(tracks_router)
app.include_router(territories_router)
app.include_router(territory_analysis_router)
app.include_router(territory_list_router)
app.include_router(geojson_router)
app.include_router(events_router)
