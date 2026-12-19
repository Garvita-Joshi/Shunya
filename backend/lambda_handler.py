"""AWS Lambda ASGI entrypoint wrapping the Shunya FastAPI application via Mangum."""

from __future__ import annotations

from mangum import Mangum

from .app import app

# lifespan="off": FastAPI initialization runs cleanly once per Lambda cold start,
# supporting API Gateway HTTP API (v2), REST API (v1), ALB, and Lambda Function URLs.
handler = Mangum(app, lifespan="off")
