# Multi-stage production Dockerfile for DabbaDrop FastAPI & ARQ Worker
FROM python:3.12-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --system dabbadrop && \
    useradd --system --gid dabbadrop --create-home dabbadrop

COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini .
COPY alembic ./alembic
COPY src ./src
COPY start.sh .

RUN chmod +x /app/start.sh && \
    mkdir -p /app/uploads /app/private_uploads && \
    chown -R dabbadrop:dabbadrop /app

USER dabbadrop

EXPOSE 8000

CMD ["/app/start.sh"]
