FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Installera beroenden via uv från låsfilen (reproducerbart).
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Playwright headless chromium + dess OS-beroenden (löser ICA:s AWS-WAF-challenge för ecom-pris-tokenen,
# se ICA-ECOM-API.md). Browsern cachas i /root/.cache/ms-playwright; containern kör som root.
RUN /app/.venv/bin/playwright install --with-deps chromium

# Applikationen: api/-paketet + statisk frontend i web/.
COPY api ./api
COPY web ./web

ENV PATH="/app/.venv/bin:$PATH" \
    DB_PATH=/data/stores.db
RUN mkdir -p /data

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
