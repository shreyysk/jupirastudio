# Runs the Flask app (admin, booking form, stats). Any host that runs Docker works.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FLASK_APP=wsgi.py APP_ENV=production
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home app && mkdir -p /app/instance && chown -R app /app/instance
USER app
EXPOSE 8000
# Keep /app/instance on a persistent volume when using SQLite or local uploads.
CMD ["sh", "-c", "flask db upgrade && gunicorn wsgi:app"]
