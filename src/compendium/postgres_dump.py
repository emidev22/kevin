"""Create a standalone PostgreSQL dump of the Compendium schema."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy.engine import make_url


def export_postgres_dump(database_url: str, output_path: Path | str) -> Path:
    """Write only the ``compendium`` schema using the installed ``pg_dump`` utility."""
    executable = shutil.which("pg_dump")
    if executable is None:
        raise RuntimeError("pg_dump is not installed or not available on PATH")
    url = make_url(database_url)
    if not url.database:
        raise ValueError("The PostgreSQL URL must include a database name")
    env = os.environ.copy()
    if url.password is not None:
        env["PGPASSWORD"] = url.password
    sslmode = url.query.get("sslmode")
    if isinstance(sslmode, str):
        env["PGSSLMODE"] = sslmode

    command = [executable, "--no-owner", "--no-privileges", "--schema=compendium"]
    if url.host:
        command.extend(["--host", url.host])
    if url.port:
        command.extend(["--port", str(url.port)])
    if url.username:
        command.extend(["--username", url.username])
    command.extend(["--dbname", url.database])

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            result = subprocess.run(command, stdout=stream, stderr=subprocess.PIPE, env=env, check=False)
            if result.returncode:
                details = result.stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"pg_dump failed with status {result.returncode}: {details or 'no error output'}")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return output_path
