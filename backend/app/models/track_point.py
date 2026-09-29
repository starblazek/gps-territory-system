from datetime import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import Float, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry

from app.database import Base

if TYPE_CHECKING:
    from app.models.track import Track


class TrackPoint(Base):
    __tablename__ = "track_points"

    __table_args__ = (
        UniqueConstraint("track_id", "client_point_id", name="uq_track_id_client_point_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True)
    client_point_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    location = mapped_column(Geometry(geometry_type="POINT", srid=4326), nullable=False)
    accuracy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    speed: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    track: Mapped["Track"] = relationship("Track", back_populates="points")
