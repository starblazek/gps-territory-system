"""Инициализация, распечатка (unseal) и первичная настройка HashiCorp Vault для gps-system.

Что делает скрипт:
1. Ждёт ответа от Vault.
2. Если Vault ещё не инициализирован — инициализирует его (1 unseal-ключ для локальной лабы)
   и сохраняет ключи в backend/vault/init-keys.json (файл в .gitignore).
3. Если Vault запечатан (sealed) — распечатывает его ключом из init-keys.json.
4. Временно авторизуется root-токеном (только на время настройки):
   - включает KV v2 движок секретов на пути `secret/`;
   - записывает секреты подключения к БД в `secret/data/gps-system/database`;
   - загружает read-only политику `gps-backend-read`;
   - включает AppRole и создаёт роль `gps-backend` с этой политикой;
   - записывает в `backend/.env` ТОЛЬКО VAULT_ADDR, VAULT_MOUNT_POINT, VAULT_SECRET_PATH,
     VAULT_ROLE_ID и VAULT_SECRET_ID (без root-токена и без паролей БД).
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

import hvac
import requests
from hvac import exceptions as hvac_exceptions

BACKEND_DIR = Path(__file__).resolve().parent.parent
KEYS_FILE = BACKEND_DIR / "vault" / "init-keys.json"
POLICY_FILE = BACKEND_DIR / "vault" / "policies" / "gps-backend-read.hcl"
ENV_FILE = BACKEND_DIR / ".env"

POLICY_NAME = "gps-backend-read"
APPROLE_NAME = "gps-backend"
MOUNT_POINT = "secret"
SECRET_PATH = "gps-system/database"


def wait_for_vault(vault_addr: str, timeout_s: int = 30) -> hvac.Client:
    client = hvac.Client(url=vault_addr, timeout=5)
    deadline = time.monotonic() + timeout_s
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            client.sys.is_initialized()
            return client
        except requests.exceptions.RequestException as exc:
            last_error = exc
            time.sleep(1)
    raise RuntimeError(
        f"Vault не отвечает по адресу {vault_addr} в течение {timeout_s} с. "
        f"Запустите контейнер: docker compose up -d vault"
    ) from last_error


def init_or_load_keys(client: hvac.Client) -> dict[str, str]:
    if not client.sys.is_initialized():
        print("Vault не инициализирован. Выполняю первичную инициализацию...")
        result = client.sys.initialize(secret_shares=1, secret_threshold=1)
        keys = {
            "unseal_key": result["keys"][0],
            "root_token": result["root_token"],
        }
        KEYS_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEYS_FILE.write_text(json.dumps(keys, indent=2), encoding="utf-8")
        try:
            os.chmod(KEYS_FILE, 0o600)
        except OSError:
            pass
        print(f"Ключи инициализации сохранены в {KEYS_FILE} (в .gitignore).")
        return keys

    if not KEYS_FILE.exists():
        raise RuntimeError(
            f"Vault уже инициализирован, но файл {KEYS_FILE} не найден. "
            "Без него невозможно распечатать или настроить Vault."
        )
    return json.loads(KEYS_FILE.read_text(encoding="utf-8"))


def ensure_unsealed(client: hvac.Client, unseal_key: str) -> None:
    if client.sys.is_sealed():
        print("Vault запечатан (sealed). Распечатываю...")
        client.sys.submit_unseal_key(unseal_key)
        if client.sys.is_sealed():
            raise RuntimeError("Не удалось распечатать Vault.")
        print("Vault успешно распечатан (unsealed).")
    else:
        print("Vault уже распечатан (unsealed).")


def ensure_kv_v2_mount(client: hvac.Client) -> None:
    mounts = client.sys.list_mounted_secrets_engines()["data"]
    if f"{MOUNT_POINT}/" not in mounts:
        print(f"Включаю KV v2 движок секретов на пути '{MOUNT_POINT}/'...")
        client.sys.enable_secrets_engine(
            backend_type="kv",
            path=MOUNT_POINT,
            options={"version": "2"},
        )
    else:
        print(f"KV v2 движок '{MOUNT_POINT}/' уже включён.")


def ensure_db_secrets(client: hvac.Client, args: argparse.Namespace) -> None:
    exists = False
    try:
        client.secrets.kv.v2.read_secret_version(
            path=SECRET_PATH,
            mount_point=MOUNT_POINT,
            raise_on_deleted_version=True,
        )
        exists = True
    except hvac_exceptions.InvalidPath:
        exists = False

    if exists and not args.update_secrets:
        print(
            f"Секрет '{MOUNT_POINT}/{SECRET_PATH}' уже существует — оставляю без изменений "
            "(используйте --update-secrets для перезаписи)."
        )
        return

    user = args.db_user
    password = args.db_password
    host = args.db_host
    port = args.db_port
    db_name = args.db_name
    db_url = args.db_url or (
        f"postgresql+psycopg://{quote_plus(user)}:{quote_plus(password)}"
        f"@{host}:{port}/{quote_plus(db_name)}"
    )

    secret_payload = {
        "POSTGRES_USER": user,
        "POSTGRES_PASSWORD": password,
        "POSTGRES_DB": db_name,
        "POSTGRES_HOST": host,
        "POSTGRES_PORT": str(port),
        "DATABASE_URL": db_url,
    }
    client.secrets.kv.v2.create_or_update_secret(
        path=SECRET_PATH,
        secret=secret_payload,
        mount_point=MOUNT_POINT,
    )
    action = "обновлён" if exists else "записан"
    print(f"Секрет БД {action} по пути '{MOUNT_POINT}/data/{SECRET_PATH}'.")


def ensure_policy_and_approle(client: hvac.Client) -> None:
    policy_hcl = POLICY_FILE.read_text(encoding="utf-8")
    client.sys.create_or_update_policy(name=POLICY_NAME, policy=policy_hcl)
    print(f"Read-only политика '{POLICY_NAME}' применена.")

    auth_methods = client.sys.list_auth_methods()["data"]
    if "approle/" not in auth_methods:
        print("Включаю метод авторизации AppRole...")
        client.sys.enable_auth_method(method_type="approle")

    client.auth.approle.create_or_update_approle(
        role_name=APPROLE_NAME,
        token_policies=[POLICY_NAME],
        token_ttl="1h",
        token_max_ttl="4h",
        secret_id_num_uses=0,
    )
    print(f"AppRole '{APPROLE_NAME}' настроена с политикой '{POLICY_NAME}'.")


def read_existing_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if not ENV_FILE.exists():
        return values
    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
    return values


def write_env_file(vault_addr: str, role_id: str, secret_id: str) -> None:
    content = (
        "# Сгенерировано scripts/init_vault.py\n"
        "# В этом файле только параметры входа в Vault (AppRole, права только на чтение).\n"
        "# Пароли и строка подключения к БД хранятся в HashiCorp Vault.\n"
        f"VAULT_ADDR={vault_addr}\n"
        f"VAULT_MOUNT_POINT={MOUNT_POINT}\n"
        f"VAULT_SECRET_PATH={SECRET_PATH}\n"
        f"VAULT_ROLE_ID={role_id}\n"
        f"VAULT_SECRET_ID={secret_id}\n"
    )
    ENV_FILE.write_text(content, encoding="utf-8")
    print(f"Файл {ENV_FILE} обновлён (только Vault AppRole, без root-токена и паролей БД).")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Инициализация и настройка HashiCorp Vault для gps-system"
    )
    parser.add_argument(
        "--vault-addr",
        default=os.environ.get("VAULT_ADDR", "http://localhost:8200"),
        help="URL Vault (по умолчанию http://localhost:8200)",
    )
    parser.add_argument(
        "--unseal-only",
        action="store_true",
        help="Только распечатать (unseal) Vault после перезапуска контейнера",
    )
    parser.add_argument(
        "--update-secrets",
        action="store_true",
        help="Перезаписать секреты БД в Vault новыми значениями",
    )
    parser.add_argument(
        "--rotate-secret-id",
        action="store_true",
        help="Сгенерировать новый VAULT_SECRET_ID и обновить backend/.env",
    )
    parser.add_argument(
        "--db-user",
        default=os.environ.get("POSTGRES_USER", "postgres"),
    )
    parser.add_argument(
        "--db-password",
        default=os.environ.get("POSTGRES_PASSWORD", "postgres"),
    )
    parser.add_argument(
        "--db-name",
        default=os.environ.get("POSTGRES_DB", "territory_db"),
    )
    parser.add_argument(
        "--db-host",
        default=os.environ.get("POSTGRES_HOST", "localhost"),
    )
    parser.add_argument(
        "--db-port",
        default=os.environ.get("POSTGRES_PORT", "5432"),
    )
    parser.add_argument(
        "--db-url",
        default=os.environ.get("DATABASE_URL"),
        help="Явный DATABASE_URL (если не указан — собирается из --db-* параметров)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    client = wait_for_vault(args.vault_addr)
    keys = init_or_load_keys(client)
    ensure_unsealed(client, keys["unseal_key"])

    if args.unseal_only:
        return 0

    client.token = keys["root_token"]
    if not client.is_authenticated():
        raise RuntimeError("Не удалось авторизоваться в Vault с root_token из init-keys.json.")

    ensure_kv_v2_mount(client)
    ensure_db_secrets(client, args)
    ensure_policy_and_approle(client)

    role_id = client.auth.approle.read_role_id(role_name=APPROLE_NAME)["data"]["role_id"]
    existing_env = read_existing_env()
    existing_secret_id = existing_env.get("VAULT_SECRET_ID", "")

    if not existing_secret_id or args.rotate_secret_id or existing_env.get("VAULT_ROLE_ID") != role_id:
        secret_id = client.auth.approle.generate_secret_id(role_name=APPROLE_NAME)["data"]["secret_id"]
        write_env_file(args.vault_addr, role_id, secret_id)
    else:
        print("В backend/.env уже заданы валидные VAULT_ROLE_ID и VAULT_SECRET_ID (пропуск генерации).")

    print("\nГотово! Проверить веб-интерфейс Vault можно по адресу:", f"{args.vault_addr}/ui")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        raise SystemExit(1)
