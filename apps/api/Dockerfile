FROM python:3.12-slim
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY apps/api apps/api
RUN uv sync --frozen --no-dev --package cnr-api
RUN useradd --system app && mkdir -p /data/rag && chown app /data/rag
USER app
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "cnr_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
