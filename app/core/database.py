from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, declarative_base, sessionmaker, with_loader_criteria

from app.core.config import settings
from app.core.model_mixins import DemoDataMixin

DATABASE_URL = settings.DATABASE_URL
if not DATABASE_URL:
    if settings.ENVIRONMENT == "prod":
        raise RuntimeError("DATABASE_URL is required in production.")
    DATABASE_URL = "sqlite:///./gym_local.db"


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
if settings.ENVIRONMENT == "prod" and IS_SQLITE:
    raise RuntimeError("SQLite is not supported in production.")

SQLALCHEMY_ECHO = settings.SQLALCHEMY_ECHO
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


@event.listens_for(Session, "do_orm_execute")
def exclude_demo_data_in_production(execute_state):
    if settings.ENVIRONMENT == "prod" and execute_state.is_select:
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                DemoDataMixin,
                lambda model: model.is_demo.is_(False),
                include_aliases=True,
            )
        )


def get_db() :
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
