FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml requirements.lock ./
COPY backend ./backend
COPY knowledge ./knowledge
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-deps -e ./knowledge -e . \
    && useradd --create-home app && mkdir -p /app/.local && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
