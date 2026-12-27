import os
from dotenv import load_dotenv
from pathlib import Path
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, delete
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from app.models.job import Job

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


@pytest.fixture(scope="session")
def test_db_engine():
    database_url = os.getenv("PAYFLOW_TEST_DATABASE_URL")

    if not database_url:
        if os.getenv("SKIP_INTEGRATION_TESTS") == "1":
            pytest.skip("Integration tests explicitly skipped.")
        pytest.fail("PAYFLOW_TEST_DATABASE_URL must be set for integration tests.")

    if make_url(database_url).get_backend_name() != "postgresql":
        pytest.fail("Integration tests require PostgreSQL.")

    alembic_cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(PROJECT_ROOT / "migration"))
    alembic_cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def recovery_db(test_db_engine):
    SessionFactory = sessionmaker(bind=test_db_engine, expire_on_commit=False)

    with SessionFactory() as db:
        try:
            db.execute(delete(Job))
            db.commit()
            yield db
        finally:
            db.rollback()
            db.execute(delete(Job))
            db.commit()

