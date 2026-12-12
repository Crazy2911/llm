"""Top-level ASGI entry point so `uvicorn main:app --host 0.0.0.0 --port 8000` works in ECS Express Mode."""
from app.main import app  # noqa: F401
