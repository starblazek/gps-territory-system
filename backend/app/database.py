from pathlib import Path
from typing import Generator

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.vault_client import load_database_secrets_from_vault

# Base directory for the backend (where .env is located)
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # Параметры подключения к HashiCorp Vault (AppRole, только чтение).
    # Сами учётные данные БД не хранятся в .env и не зашиваются в код.
    VAULT_ADDR: str = "http://localhost:8200"
    VAULT_MOUNT_POINT: str = "secret"
    VAULT_SECRET_PATH: str = "gps-system/database"
    VAULT_ROLE_ID: str | None = None
    VAULT_SECRET_ID: str | None = None

    # Используется только для автотестов (pytest), чтобы не трогать рабочую БД и Vault.
    TEST_DATABASE_URL: str | None = None

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


def _resolve_database_url(cfg: Settings) -> str:
    if cfg.TEST_DATABASE_URL:
        return cfg.TEST_DATABASE_URL

    db_secrets = load_database_secrets_from_vault(
        vault_addr=cfg.VAULT_ADDR,
        role_id=cfg.VAULT_ROLE_ID,
        secret_id=cfg.VAULT_SECRET_ID,
        mount_point=cfg.VAULT_MOUNT_POINT,
        secret_path=cfg.VAULT_SECRET_PATH,
    )
    return db_secrets["DATABASE_URL"]


settings = Settings()
database_url = _resolve_database_url(settings)

engine = create_engine(
    database_url,
    echo=False,
    future=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
