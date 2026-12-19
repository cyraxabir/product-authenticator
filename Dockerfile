# Build dependencies in an isolated stage; keep compilers and pip cache out of runtime.
FROM python:3.11-slim AS builder

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN python -m venv "$VIRTUAL_ENV"
WORKDIR /build
COPY requirements-prod.txt .
RUN pip install --no-cache-dir -r requirements-prod.txt

FROM python:3.11-slim AS runtime

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini start.sh ./
COPY alembic ./alembic
COPY app ./app
COPY static ./static
RUN chmod +x start.sh

EXPOSE 8000
CMD ["./start.sh"]
