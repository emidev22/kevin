"""Kevin-owned adapter supplying the application database to Compendium commands."""

from __future__ import annotations

import sys

from compendium.cli import cli


def main() -> None:
    """Run offline commands directly and inject Kevin's resources only when needed."""
    arguments = sys.argv[1:]
    if "-h" in arguments or "--help" in arguments:
        cli()
        return
    requires_database = bool(
        arguments
        and (
            arguments[0] in {"seed", "inspect"}
            or (arguments[0] == "export" and len(arguments) > 1 and arguments[1] == "postgres")
        )
    )
    if not requires_database:
        cli()
        return

    from src.config import settings
    from src.database import async_session_maker

    cli(obj={"session_factory": async_session_maker, "database_url": settings.database_url})
