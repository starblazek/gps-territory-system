from datetime import datetime, timezone
from sqlalchemy import Float, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry

from app.database import Base


class VirtualTerritory(Base):
    __tablename__ = "virtual_territories"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # The current owner of this territory
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # One track -> max one territory
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    # Stored area in square meters
    area_m2: Mapped[float] = mapped_column(Float, nullable=False)
    # Valid MultiPolygon in EPSG:4326
    geometry = mapped_column(Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    track = relationship("Track")
    owner = relationship("User")
