FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

WORKDIR /app

# Astral's recommended Docker environment settings
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV PYTHONUNBUFFERED=1

# 1. Install dependencies first (cached layer)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

# 2. Copy the rest of the application
COPY . .

# 3. Apply database migrations before starting the bot
CMD ["sh", "-c", "uv run alembic upgrade head && exec uv run python -m src.main"]