FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# DJANGO_DEBUG (already the one flag that switches the whole app between dev
# and production behavior — secure cookies, HSTS, etc.) also picks the
# server here: `runserver` for local auto-reload, or gunicorn for anything
# else. `gthread` workers (not the sync default) mean a request blocked on
# slow I/O — an SMTP call sending an OTP email is the one in this app — only
# ties up one thread, not the whole worker process, so it doesn't stall
# other users' requests landing on the same worker. Worker/thread counts are
# env-tunable per deployment rather than hardcoded.
CMD ["sh", "-c", "python manage.py migrate --noinput && \
  if [ \"$DJANGO_DEBUG\" = \"true\" ] || [ \"$DJANGO_DEBUG\" = \"1\" ]; then \
    python manage.py runserver 0.0.0.0:8000; \
  else \
    gunicorn config.wsgi:application \
      --bind 0.0.0.0:8000 \
      --worker-class gthread \
      --workers ${GUNICORN_WORKERS:-3} \
      --threads ${GUNICORN_THREADS:-4} \
      --worker-tmp-dir /dev/shm \
      --timeout ${GUNICORN_TIMEOUT:-30} \
      --access-logfile - \
      --error-logfile -; \
  fi"]
