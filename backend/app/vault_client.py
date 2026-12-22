import logging
from typing import Any
from urllib.parse import quote_plus

import hvac
import requests
from hvac import exceptions as hvac_exceptions

logger = logging.getLogger(__name__)


def _build_database_url(secret_data: dict[str, Any]) -> str:
    """Return DATABASE_URL from secret data or construct it from POSTGRES_* keys."""
    explicit_url = secret_data.get("DATABASE_URL")
    if isinstance(explicit_url, str) and explicit_url.strip():
        return explicit_url.strip()

    required_keys = (
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
    )
    missing = [key for key in required_keys if not secret_data.get(key)]
    if missing:
        raise RuntimeError(
            "В секрете Vault отсутствуют ключи для подключения к БД: "
            + ", ".join(missing)
            + " (либо задайте DATABASE_URL)."
        )

    user = quote_plus(str(secret_data["POSTGRES_USER"]))
    password = quote_plus(str(secret_data["POSTGRES_PASSWORD"]))
    host = str(secret_data["POSTGRES_HOST"])
    port = str(secret_data["POSTGRES_PORT"])
    db_name = quote_plus(str(secret_data["POSTGRES_DB"]))
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{db_name}"


def load_database_secrets_from_vault(
    *,
    vault_addr: str,
    role_id: str | None,
    secret_id: str | None,
    mount_point: str = "secret",
    secret_path: str = "gps-system/database",
    timeout_s: int = 5,
) -> dict[str, Any]:
    """Authenticate to HashiCorp Vault via AppRole and read DB secrets from KV v2.

    Secret values are never logged or included in exception messages.
    """
    if not role_id or not secret_id:
        raise RuntimeError(
            "Не заданы VAULT_ROLE_ID и/или VAULT_SECRET_ID. "
            "Запустите Vault и выполните: python scripts/init_vault.py"
        )

    client = hvac.Client(url=vault_addr, timeout=timeout_s)

    try:
        health = client.sys.read_health_status(method="GET")
        if isinstance(health, requests.Response):
            status_code = health.status_code
            if status_code == 501:
                raise RuntimeError(
                    "HashiCorp Vault не инициализирован. Выполните: python scripts/init_vault.py"
                )
            if status_code == 503:
                raise RuntimeError(
                    "HashiCorp Vault запечатан (sealed). Выполните: "
                    "python scripts/init_vault.py --unseal-only"
                )
    except RuntimeError:
        raise
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(
            f"Не удалось подключиться к HashiCorp Vault по адресу {vault_addr}. "
            "Убедитесь, что контейнер запущен: docker compose up -d vault"
        ) from exc

    try:
        login_resp = client.auth.approle.login(role_id=role_id, secret_id=secret_id)
        client.token = login_resp["auth"]["client_token"]
    except (hvac_exceptions.VaultError, requests.exceptions.RequestException, KeyError) as exc:
        raise RuntimeError(
            "Ошибка авторизации AppRole в HashiCorp Vault. "
            "Проверьте VAULT_ROLE_ID и VAULT_SECRET_ID в backend/.env."
        ) from exc

    try:
        secret_resp = client.secrets.kv.v2.read_secret_version(
            path=secret_path,
            mount_point=mount_point,
            raise_on_deleted_version=True,
        )
        secret_data: dict[str, Any] = secret_resp["data"]["data"]
    except hvac_exceptions.InvalidPath as exc:
        raise RuntimeError(
            f"Секрет '{mount_point}/{secret_path}' не найден в HashiCorp Vault."
        ) from exc
    except hvac_exceptions.Forbidden as exc:
        raise RuntimeError(
            f"Доступ к секрету '{mount_point}/{secret_path}' запрещён политикой Vault."
        ) from exc
    except (hvac_exceptions.VaultError, requests.exceptions.RequestException, KeyError) as exc:
        raise RuntimeError(
            f"Не удалось прочитать секрет '{mount_point}/{secret_path}' из HashiCorp Vault."
        ) from exc
    finally:
        # Токен нужен только на момент чтения секретов при старте — сразу отзываем его.
        try:
            if client.token:
                client.auth.token.revoke_self()
        except Exception:
            logger.debug("Не удалось отозвать временный AppRole-токен Vault", exc_info=True)

    database_url = _build_database_url(secret_data)
    logger.info(
        "Секреты БД успешно загружены из Vault (%s/%s, ключи: %s)",
        mount_point,
        secret_path,
        ", ".join(sorted(secret_data.keys())),
    )
    return {
        "POSTGRES_USER": secret_data.get("POSTGRES_USER"),
        "POSTGRES_PASSWORD": secret_data.get("POSTGRES_PASSWORD"),
        "POSTGRES_DB": secret_data.get("POSTGRES_DB"),
        "POSTGRES_HOST": secret_data.get("POSTGRES_HOST"),
        "POSTGRES_PORT": secret_data.get("POSTGRES_PORT"),
        "DATABASE_URL": database_url,
    }
