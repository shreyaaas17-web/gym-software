from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///./gym_local.db"


def normalize_database_url(url: str) -> str:
    """Accept URLs exactly as Neon / Supabase / Render give them.

    postgres://...      -> postgresql+psycopg://...
    postgresql://...    -> postgresql+psycopg://...  (uses the psycopg 3 driver)
    """
    url = url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = normalize_database_url(DATABASE_URL)
IS_SQLITE = DATABASE_URL.startswith("sqlite")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    return default


SQLALCHEMY_ECHO = _parse_bool(os.getenv("SQLALCHEMY_ECHO"), default=False)
if IS_SQLITE:
    engine = create_engine(
        DATABASE_URL, echo=SQLALCHEMY_ECHO, connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(DATABASE_URL, echo=SQLALCHEMY_ECHO, pool_pre_ping=True)


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db() :
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
