"""Database engine and asynchronous session management."""

from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import text
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import settings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

# Create async engine for PostgreSQL
async_engine = create_async_engine(
    settings.database_url,
    echo=(settings.ENVIRONMENT == "development"),
    future=True,
    pool_pre_ping=True,
)

# Async session factory
# ✅ New

async_session_maker = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncGenerator[AsyncSession]:
    """Dependency helper providing a scoped async session."""
    async with async_session_maker() as session:
        yield session


async def check_database_connection() -> bool:
    """Verifies that the PostgreSQL database is reachable."""
    try:
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False
