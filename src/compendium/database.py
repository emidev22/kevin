"""Adapters for host-managed asynchronous SQLAlchemy database resources."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

SessionFactory = Callable[[], AsyncSession]


def create_session_factory(
    *,
    engine: AsyncEngine | None = None,
    session_factory: SessionFactory | None = None,
) -> SessionFactory:
    """Return a session factory without taking ownership of its engine or sessions."""
    if engine is not None and session_factory is not None:
        raise ValueError("Provide either an engine or a session factory, not both")
    if engine is not None:
        return async_sessionmaker(engine, expire_on_commit=False)
    if session_factory is not None:
        return session_factory
    raise ValueError("Provide exactly one of engine or session_factory")
