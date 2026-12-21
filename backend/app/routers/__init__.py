from app.routers.tracks import router as tracks_router
from app.routers.territories import router as territories_router
from app.routers.territory_analysis import router as territory_analysis_router
from app.routers.territory_list import router as territory_list_router
from app.routers.events import router as events_router

__all__ = [
    "tracks_router",
    "territories_router",
    "territory_analysis_router",
    "territory_list_router",
    "events_router",
]
