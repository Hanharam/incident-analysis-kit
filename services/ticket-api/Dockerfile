FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PATH="/srv/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-cache
COPY app ./app
USER nobody
# 결제사 프로세스는 계측하지 않는다
CMD ["sh", "-c", "uvicorn app.internal.fake_payment_gateway:app --host 127.0.0.1 --port 9000 --log-level warning & exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
