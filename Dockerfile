# Dockerfile for Django application
# This Dockerfile is used to build the Docker image for the Django application.
# https://hub.docker.com/_/python
FROM python:3.12-slim

# Environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ripgrep \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Make the docker-entrypoint.sh file executable
RUN chmod +x /app/docker-entrypoint.sh

# Create repositories directory
RUN mkdir -p /repositories

# Expose port
EXPOSE 8000

# Start gunicorn server
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "--error-logfile", "-", "--log-level", "info"]
