"""FastAPI application entry point.

Run locally:  uvicorn app:app --reload --port 8000   (from backend/)
Run via Docker:  make local-up
"""

from dotenv import load_dotenv

load_dotenv()  # Must run before importing anything that reads env vars

from responsible_rag.api import create_app  # noqa: E402

app = create_app()
