from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.models.user import User


def current_user_dependency(
    db: Session = Depends(get_db),
    x_user: str | None = Header(default=None, alias="X-User"),
) -> User:
    """Temporary request identity until a real authentication system is added."""
    if not x_user or not x_user.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-User header is required until authentication is implemented",
        )
    username = x_user.strip()
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        user = User(username=username)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.query(User).filter(User.username == username).one()
        else:
            db.refresh(user)
    return user
