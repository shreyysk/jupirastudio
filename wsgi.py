"""Entry point for production servers, e.g. `gunicorn wsgi:app`."""
from jupira import create_app

app = create_app()
