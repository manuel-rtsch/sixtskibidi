# Backend image. The first build downloads Python and the packages; after that Docker reuses the cached layers,
# so a rebuild after a code change only copies `app` again (a few seconds).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# Dependencies first: this layer only changes when requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The mock mode reads recorded real Sixt answers from tests/fixtures (relative to the app folder).
COPY app ./app
COPY tests/fixtures ./tests/fixtures

ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
