#!/bin/sh

set -e

echo "Running migrations..."
python manage.py migrate --noinput
if [ "$DJANGO_SUPERUSER_USERNAME" ]; then
  python manage.py ensure_adminuser --username="$DJANGO_SUPERUSER_USERNAME" \
    --email="$DJANGO_SUPERUSER_EMAIL" \
    --password="$DJANGO_SUPERUSER_PASSWORD"
fi

echo "Collecting static..."
python manage.py collectstatic --noinput

echo "Starting server..."
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --access-logfile - \
  --error-logfile - \
  --log-level info \
  --capture-output