FROM python:3.13-slim

# Security updates newer than the base image. pip is not needed: uv installs the packages.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* \
    && pip uninstall -y --root-user-action=ignore pip

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-build --no-dev --no-install-project

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

# Fails the build if a module needs a package that only exists in the dev environment.
RUN python -c "import app.main, app.llm.mock, app.llm.gemini"

RUN useradd --create-home app
USER app

EXPOSE 8000
# Migrations run on start, so `docker compose up` needs no extra step.
# Uvicorn trusts X-Forwarded-For only from FORWARDED_ALLOW_IPS (set in docker-compose.yml).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
