FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
# APP_DIR selects which mounted source tree to serve (see docker-compose.yml).
CMD ["sh", "-c", "cd ${APP_DIR:-/srv/app} && exec uvicorn assist.main:app --host 0.0.0.0 --port 8000"]
