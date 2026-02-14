import os
from collections.abc import AsyncGenerator

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import get_session
from app.main import app

DATABASE_HOST = os.getenv("DATABASE_HOST", "localhost")
DATABASE_PORT = os.getenv("DATABASE_PORT", "5433")
DATABASE_USER = os.getenv("DATABASE_USER", "postgres")
DATABASE_PASSWORD = os.getenv("DATABASE_PASSWORD", "postgres")

BASE_URL = f"postgresql+asyncpg://{DATABASE_USER}:{DATABASE_PASSWORD}@{DATABASE_HOST}:{DATABASE_PORT}"
TEST_DATABASE_URL = f"{BASE_URL}/auth_test_db"

engine = create_async_engine(TEST_DATABASE_URL, echo=True)

async_test_session = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


@pytest.fixture(scope="session", autouse=True)
async def create_test_database():
    """Create the test database, run migrations, then drop it after all tests."""
    # Connect to the default 'postgres' db to create/drop the test db
    default_engine = create_async_engine(
        f"{BASE_URL}/postgres", isolation_level="AUTOCOMMIT"
    )

    async with default_engine.connect() as conn:
        result = await conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = 'auth_test_db'")
        )
        if not result.scalar():
            await conn.execute(text("CREATE DATABASE auth_test_db"))

    await default_engine.dispose()

    # Run Alembic migrations
    cfg = Config("alembic.ini")
    cfg.set_main_option(
        "sqlalchemy.url",
        TEST_DATABASE_URL.replace("+asyncpg", "+psycopg2"),
    )
    command.upgrade(cfg, "head")

    yield

    # Downgrade and drop the test database
    command.downgrade(cfg, "base")

    await engine.dispose()

    default_engine = create_async_engine(
        f"{BASE_URL}/postgres", isolation_level="AUTOCOMMIT"
    )
    async with default_engine.connect() as conn:
        await conn.execute(text("DROP DATABASE IF EXISTS auth_test_db WITH (FORCE)"))
    await default_engine.dispose()


@pytest.fixture
async def session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a transactional test database session that rolls back after each test."""
    async with engine.connect() as conn:
        txn = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        yield session

        await session.close()
        await txn.rollback()


@pytest.fixture
async def client(session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an httpx AsyncClient with the DB session overridden to use the test DB."""

    async def _override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_session] = _override_get_session

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()
