from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry

from app.database import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.track_point import TrackPoint


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sport_type: Mapped[str] = mapped_column(String(50), nullable=False, default="running")
    # LineString built from TrackPoints after finishing the track (SRID 4326)
    geometry = mapped_column(Geometry(geometry_type="LINESTRING", srid=4326), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="tracks")
    points: Mapped[List["TrackPoint"]] = relationship(
        "TrackPoint",
        back_populates="track",
        cascade="all, delete-orphan",
        order_by="TrackPoint.timestamp",
    )

    @property
    def status(self) -> str:
        return "finished" if self.finished_at else "active"
