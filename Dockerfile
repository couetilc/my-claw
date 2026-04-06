FROM python:3.13-slim AS base

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Install dependencies first (cached layer)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy application code
COPY . .

# Collect static files
RUN uv run python manage.py collectstatic --noinput

# Make run.sh executable
RUN chmod +x run.sh

EXPOSE 8000

ENTRYPOINT ["./run.sh"]
CMD ["uv", "run", "uvicorn", "my_claw.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
