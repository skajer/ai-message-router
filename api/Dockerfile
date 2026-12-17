FROM python:3.13-slim AS base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
USER nobody

# Testy: docker run --rm $(docker build -q --target test ./api)
FROM base AS test
USER root
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests ./tests
USER nobody
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

# Ostatni etap to obraz, który uruchamia docker compose. Nie ma w nim testów ani pytest.
FROM base
HEALTHCHECK --interval=5s --timeout=3s --start-period=15s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8000/health')"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
