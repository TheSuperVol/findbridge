"""One-command local launcher for Finbridge (development/testing only)."""
from __future__ import annotations

import importlib.util
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)


def ensure_dependencies() -> None:
    required = ("fastapi", "uvicorn", "sqlalchemy", "cryptography", "multipart", "jinja2", "dotenv", "itsdangerous")
    if all(importlib.util.find_spec(name) for name in required):
        return
    print("[Finbridge] Устанавливаю зависимости проекта...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])


def ensure_env() -> None:
    env_file = ROOT / ".env"
    if env_file.exists():
        return
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        ensure_dependencies()
        from cryptography.fernet import Fernet
    values = {
        "APP_NAME": "Finbridge",
        "APP_ENV": "development",
        "DATABASE_URL": "sqlite:///./data/finbridge.db",
        "SESSION_SECRET": secrets.token_urlsafe(48),
        "FIELD_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
        "ADMIN_ENTRY_PATH": "admin",
        "ADMIN_EMAIL": "admin@localhost.local",
        "COOKIE_SECURE": "false",
    }
    env_file.write_text("# Автоматически создано run_local.py для локального тестирования.\n" +
                        "".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")


def bootstrap_admin() -> None:
    from sqlalchemy import select
    from app.database import init_db, SessionLocal
    from app.models import User
    from app.security import hash_password
    from app.services import ensure_wallet, audit
    from app.config import settings

    init_db()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == settings.admin_email))
        if user is None:
            user = User(email=settings.admin_email, password_hash=hash_password("admin", allow_short=True),
                        role="admin", full_name="Локальный администратор")
            db.add(user)
            db.flush()
            ensure_wallet(db, user.id)
            audit(db, user.id, "local_admin_bootstrapped", "user", user.id,
                  "Default local testing account created by run_local.py")
            db.commit()
            print("[Finbridge] Создан тестовый администратор.")
        elif user.role != "admin":
            raise RuntimeError(f"{settings.admin_email} уже занят не-администратором")


def main() -> None:
    ensure_dependencies()
    ensure_env()
    # Load .env before importing application modules.
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
    bootstrap_admin()

    import uvicorn
    from app.config import ADMIN_ROOT

    url = "http://127.0.0.1:8000/"
    admin_url = f"http://127.0.0.1:8000{ADMIN_ROOT}"
    print("\nFinbridge запущен локально")
    print(f"Сайт:      {url}")
    print(f"Админка:   {admin_url}")
    print("Логин:     admin")
    print("Пароль:    admin")
    print("Остановка: Ctrl+C\n")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nFinbridge остановлен.")
    except Exception as exc:
        print(f"\nНе удалось запустить Finbridge: {exc}")
        input("Нажмите Enter для выхода...")
        raise
