from app.routers.tracks import router as tracks_router
from app.routers.territories import router as territories_router
from app.routers.territory_analysis import router as territory_analysis_router

__all__ = ["tracks_router", "territories_router", "territory_analysis_router"]
