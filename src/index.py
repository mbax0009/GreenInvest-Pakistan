"""Expose the production FastAPI application to Vercel."""

from greeninvest.api.main import app

__all__ = ["app"]
