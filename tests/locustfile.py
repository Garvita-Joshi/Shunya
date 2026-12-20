"""Locust load-testing suite for Shunya API traffic, async optimisation jobs, and dynamic events.

Usage:
    locust -f tests/locustfile.py --host http://127.0.0.1:8000
    SHUNYA_AUTH_TOKEN=<bearer-jwt> locust -f tests/locustfile.py --host http://127.0.0.1:8000 --headless -u 10 -r 2 -t 30s
"""

from __future__ import annotations

import os
import uuid
from typing import Any

from locust import HttpUser, between, task


def _small_problem() -> dict[str, Any]:
    return {
        "name": "Locust Load Test",
        "guests": [
            {"id": 1, "name": "Aarav", "family_id": "F1", "elderly": False, "wheelchair": False},
            {"id": 2, "name": "Diya", "family_id": "F1", "elderly": False, "wheelchair": False},
            {"id": 3, "name": "Dada", "family_id": "F2", "elderly": True, "wheelchair": False},
            {"id": 4, "name": "Meera", "family_id": "F2", "elderly": False, "wheelchair": True},
        ],
        "tables": [
            {"id": 1, "capacity": 4, "near_heater": True, "accessible": True, "available": True},
            {"id": 2, "capacity": 4, "near_heater": False, "accessible": False, "available": True},
        ],
    }


class ShunyaApiUser(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self) -> None:
        token = os.getenv("SHUNYA_AUTH_TOKEN", "").strip()
        self.headers: dict[str, str] = {}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self.last_job_id: str | None = None
        self.session_id: str | None = None

    @task(4)
    def health_live(self) -> None:
        self.client.get("/api/health/live", name="/api/health/live")

    @task(2)
    def health_ready(self) -> None:
        self.client.get("/api/health/ready", name="/api/health/ready")

    @task(2)
    def submit_optimisation_job(self) -> None:
        if not self.headers:
            return
        resp = self.client.post(
            "/api/jobs/optimise",
            headers={**self.headers, "Idempotency-Key": f"locust-{uuid.uuid4().hex}"},
            json={
                "problem": _small_problem(),
                "strategy": "cpsat",
                "mode": "weighted",
                "time_limit_seconds": 2.0,
            },
            name="/api/jobs/optimise",
        )
        if resp.status_code == 200:
            job = resp.json().get("job") or {}
            self.last_job_id = job.get("job_id")

    @task(3)
    def poll_job_status(self) -> None:
        if not self.headers or not self.last_job_id:
            return
        self.client.get(
            f"/api/jobs/{self.last_job_id}",
            headers=self.headers,
            name="/api/jobs/{job_id}",
        )

    @task(1)
    def init_and_update_session(self) -> None:
        if not self.headers:
            return
        if not self.session_id:
            r = self.client.post(
                "/api/phase2/session/init",
                headers=self.headers,
                json={"problem": _small_problem(), "mode": "best_possible", "time_limit_seconds": 2.0},
                name="/api/phase2/session/init",
            )
            if r.status_code == 200:
                self.session_id = r.json().get("session_id")
            return
        self.client.post(
            f"/api/phase2/session/{self.session_id}/event",
            headers={**self.headers, "Idempotency-Key": f"evt-{uuid.uuid4().hex}"},
            json={
                "event_type": "add_guests",
                "payload": {"guests": [{"id": int(uuid.uuid4().int % 100000) + 100, "name": "WalkIn", "family_id": "W1"}]},
                "mode": "weighted",
                "time_limit_seconds": 2.0,
            },
            name="/api/phase2/session/{id}/event",
        )
