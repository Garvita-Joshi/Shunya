"""Abstract distributed job queue interface with Local (FaultTolerantJobManager) and AWS SQS backends."""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from backend.core.config import get_settings
from backend.core.logging import set_correlation_id
from backend.core.solver_limits import enforce_authenticated_solver_limits, solver_gate
from backend.services.dynamodb_runtime import DynamoDBRuntimeRepository, get_dynamodb_repository
from backend.services.redis_runtime import (
    FaultTolerantJobManager,
    IdempotencyConflictError,
    JobRecord,
    VersionConflictError,
    _utc_iso,
    idempotency_guard,
    job_manager,
    ws_hub,
)

logger = logging.getLogger("shunya.job_queue")


def execute_optimisation_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Pure solver execution used by both local ThreadPool workers and standalone SQS workers."""
    from shaadi_solver import SeatingProblem, run_optimisation

    if payload.get("simulate_transient_failures", 0) > 0:
        payload["simulate_transient_failures"] -= 1
        raise RuntimeError("Simulated transient worker interruption")

    problem_dict = payload.get("problem")
    if not problem_dict:
        raise ValueError("Missing problem payload for optimisation job.")

    prob = SeatingProblem.from_dict(problem_dict)
    effective_time = enforce_authenticated_solver_limits(
        prob, float(payload.get("time_limit_seconds", 8.0))
    )
    with solver_gate.acquire(is_public=False, wait_seconds=15.0):
        res = run_optimisation(
            prob,
            strategy=str(payload.get("strategy", "compare")),
            time_limit_seconds=effective_time,
            mode=payload.get("mode"),
        )
    return {
        "problem": prob.to_dict(),
        **res,
    }


class JobQueueBackend(ABC):
    """Queue abstraction decoupling API producers from local or SQS solver workers."""

    @abstractmethod
    def enqueue_optimisation(
        self,
        *,
        payload: dict[str, Any],
        local_fn: Optional[Callable[[JobRecord], dict[str, Any]]] = None,
        max_retries: int = 3,
        expected_version: Optional[int] = None,
        owner_user_id: Optional[int] = None,
        organisation_id: Optional[int] = None,
        wedding_id: Optional[int] = None,
        session_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
        on_update: Optional[Callable[[JobRecord], None]] = None,
    ) -> dict[str, Any]:
        """Enqueue an optimisation job and return its initial persisted JobRecord dict."""

    @abstractmethod
    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        """Retrieve persisted job state by job_id."""


class LocalJobQueueBackend(JobQueueBackend):
    """Default local mode backed by FaultTolerantJobManager (+ optional DynamoDB state mirror)."""

    def __init__(
        self,
        manager: FaultTolerantJobManager | None = None,
        ddb_repo: DynamoDBRuntimeRepository | None = None,
    ) -> None:
        self._manager = manager or job_manager
        self._ddb = ddb_repo

    def _repo(self) -> Optional[DynamoDBRuntimeRepository]:
        return self._ddb or get_dynamodb_repository()

    def enqueue_optimisation(
        self,
        *,
        payload: dict[str, Any],
        local_fn: Optional[Callable[[JobRecord], dict[str, Any]]] = None,
        max_retries: int = 3,
        expected_version: Optional[int] = None,
        owner_user_id: Optional[int] = None,
        organisation_id: Optional[int] = None,
        wedding_id: Optional[int] = None,
        session_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
        on_update: Optional[Callable[[JobRecord], None]] = None,
    ) -> dict[str, Any]:
        def _wrapped_update(j: JobRecord) -> None:
            repo = self._repo()
            if repo is not None:
                try:
                    repo.put_job(j.to_dict())
                except Exception as exc:
                    logger.warning("Failed to mirror job %s to DynamoDB: %s", j.job_id, exc)
            if on_update:
                on_update(j)

        fn = local_fn or (lambda _j: execute_optimisation_payload(payload))
        job = self._manager.submit(
            job_type="optimisation",
            fn=fn,
            max_retries=max_retries,
            expected_version=expected_version,
            owner_user_id=owner_user_id,
            organisation_id=organisation_id,
            wedding_id=wedding_id,
            session_id=session_id,
            on_update=_wrapped_update,
        )
        data = job.to_dict()
        repo = self._repo()
        if repo is not None:
            try:
                repo.put_job(data)
            except Exception as exc:
                logger.warning("Failed to persist initial job %s to DynamoDB: %s", job.job_id, exc)
        return data

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        rec = self._manager.get(job_id)
        if rec is not None:
            return rec.to_dict()
        repo = self._repo()
        if repo is not None:
            return repo.get_job(job_id)
        return None


class SQSJobQueueBackend(JobQueueBackend):
    """AWS SQS producer & consumer backend with durable status, visibility extension, and DLQ."""

    def __init__(
        self,
        *,
        queue_url: str | None = None,
        dlq_url: str | None = None,
        region_name: str | None = None,
        endpoint_url: str | None = None,
        visibility_timeout: int | None = None,
        wait_time_seconds: int | None = None,
        sqs_client: Any = None,
        ddb_repo: DynamoDBRuntimeRepository | None = None,
        local_fallback_store: FaultTolerantJobManager | None = None,
    ) -> None:
        cfg = get_settings()
        self.queue_url = queue_url if queue_url is not None else cfg.sqs_queue_url
        self.dlq_url = dlq_url if dlq_url is not None else cfg.sqs_dlq_url
        self.region_name = region_name or cfg.aws_region
        self.endpoint_url = endpoint_url if endpoint_url is not None else (cfg.sqs_endpoint_url or None)
        self.visibility_timeout = visibility_timeout or cfg.sqs_visibility_timeout_seconds
        self.wait_time_seconds = wait_time_seconds or cfg.sqs_wait_time_seconds
        self._sqs = sqs_client
        self._ddb = ddb_repo
        self._local_store = local_fallback_store or job_manager

    def _get_sqs(self) -> Any:
        if self._sqs is not None:
            return self._sqs
        import boto3

        kwargs: dict[str, Any] = {"region_name": self.region_name}
        if self.endpoint_url:
            kwargs["endpoint_url"] = self.endpoint_url
        self._sqs = boto3.client("sqs", **kwargs)
        return self._sqs

    def _persist_job(self, job_dict: dict[str, Any]) -> None:
        repo = self._ddb or get_dynamodb_repository()
        if repo is not None:
            repo.put_job(job_dict)
            return
        # Fallback local tracking when SQS runs in emulator/unit tests without DynamoDB
        with self._local_store._lock:
            rec = self._local_store._jobs.get(job_dict["job_id"])
            if rec is None:
                rec = JobRecord(
                    job_id=job_dict["job_id"],
                    job_type=job_dict.get("job_type", "optimisation"),
                )
                self._local_store._jobs[rec.job_id] = rec
            for k, v in job_dict.items():
                if hasattr(rec, k):
                    setattr(rec, k, v)

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        repo = self._ddb or get_dynamodb_repository()
        if repo is not None:
            found = repo.get_job(job_id)
            if found is not None:
                return found
        rec = self._local_store.get(job_id)
        return rec.to_dict() if rec is not None else None

    def enqueue_optimisation(
        self,
        *,
        payload: dict[str, Any],
        local_fn: Optional[Callable[[JobRecord], dict[str, Any]]] = None,
        max_retries: int = 3,
        expected_version: Optional[int] = None,
        owner_user_id: Optional[int] = None,
        organisation_id: Optional[int] = None,
        wedding_id: Optional[int] = None,
        session_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
        on_update: Optional[Callable[[JobRecord], None]] = None,
    ) -> dict[str, Any]:
        if not self.queue_url:
            raise RuntimeError("QUEUE_BACKEND=sqs requires SQS_QUEUE_URL to be configured.")

        job_id = f"job-{uuid.uuid4().hex[:10]}"
        now = _utc_iso()
        job_dict: dict[str, Any] = {
            "job_id": job_id,
            "job_type": "optimisation",
            "status": "QUEUED",
            "attempts": 0,
            "max_retries": max(1, max_retries),
            "expected_version": expected_version,
            "committed_version": None,
            "owner_user_id": owner_user_id,
            "organisation_id": organisation_id,
            "wedding_id": wedding_id,
            "session_id": session_id,
            "error": None,
            "retryable": True,
            "created_at": now,
            "updated_at": now,
            "result": None,
            "history": [{"status": "QUEUED", "at": now, "note": "Published to AWS SQS"}],
        }
        self._persist_job(job_dict)

        msg_body = json.dumps(
            {
                "job_id": job_id,
                "correlation_id": correlation_id or f"job-{job_id}",
                "max_retries": max(1, max_retries),
                "expected_version": expected_version,
                "owner_user_id": owner_user_id,
                "organisation_id": organisation_id,
                "wedding_id": wedding_id,
                "session_id": session_id,
                "payload": payload,
            },
            default=str,
        )
        self._get_sqs().send_message(QueueUrl=self.queue_url, MessageBody=msg_body)
        return job_dict

    def process_message(
        self,
        msg: dict[str, Any],
        executor_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        *,
        backoff_base_seconds: float = 0.05,
    ) -> dict[str, Any]:
        """Process a single SQS message idempotently, extending visibility and acknowledging only after persistence."""
        body = json.loads(msg["Body"])
        job_id = str(body["job_id"])
        receipt_handle = msg["ReceiptHandle"]
        cid = set_correlation_id(body.get("correlation_id") or job_id)
        max_retries = max(1, int(body.get("max_retries", 3)))
        run_fn = executor_fn or execute_optimisation_payload
        sqs = self._get_sqs()

        # Idempotent consumption guard: prevent duplicate SQS deliveries from re-running committed jobs
        existing = self.get_job(job_id)
        if existing and existing.get("status") == "COMPLETED":
            logger.info("Skipping duplicate SQS delivery for completed job %s", job_id)
            sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt_handle)
            return existing

        idem_scope = "sqs_worker"
        try:
            replayed, payload_hash = idempotency_guard.acquire(idem_scope, job_id, body)
        except IdempotencyConflictError:
            # Another worker holds in-flight lock; let visibility timeout expire rather than acking
            return existing or {"job_id": job_id, "status": "PROCESSING"}
        if replayed is not None:
            sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt_handle)
            return replayed

        job_dict = copy.deepcopy(existing) if existing else {
            "job_id": job_id,
            "job_type": "optimisation",
            "status": "QUEUED",
            "attempts": 0,
            "max_retries": max_retries,
            "expected_version": body.get("expected_version"),
            "committed_version": None,
            "owner_user_id": body.get("owner_user_id"),
            "organisation_id": body.get("organisation_id"),
            "wedding_id": body.get("wedding_id"),
            "session_id": body.get("session_id"),
            "error": None,
            "retryable": True,
            "created_at": _utc_iso(),
            "updated_at": _utc_iso(),
            "result": None,
            "history": [],
        }

        stop_hb = threading.Event()

        def _visibility_heartbeat() -> None:
            interval = max(5.0, self.visibility_timeout * 0.4)
            while not stop_hb.wait(interval):
                try:
                    sqs.change_message_visibility(
                        QueueUrl=self.queue_url,
                        ReceiptHandle=receipt_handle,
                        VisibilityTimeout=self.visibility_timeout,
                    )
                except Exception as exc:
                    logger.debug("Visibility heartbeat skipped for %s: %s", job_id, exc)
                    break

        hb_thread = threading.Thread(target=_visibility_heartbeat, daemon=True)
        hb_thread.start()

        try:
            for attempt in range(1, max_retries + 1):
                now = _utc_iso()
                job_dict["attempts"] = attempt
                job_dict["status"] = "PROCESSING"
                job_dict["updated_at"] = now
                job_dict.setdefault("history", []).append(
                    {"status": "PROCESSING", "at": now, "note": f"SQS worker attempt {attempt}/{max_retries} ({cid})"}
                )
                self._persist_job(job_dict)

                try:
                    result = run_fn(body["payload"])
                    done_at = _utc_iso()
                    job_dict["status"] = "COMPLETED"
                    job_dict["result"] = result
                    job_dict["error"] = None
                    job_dict["updated_at"] = done_at
                    job_dict["history"].append({"status": "COMPLETED", "at": done_at, "note": "Result persisted"})
                    # Persist durably BEFORE acknowledging SQS message
                    self._persist_job(job_dict)
                    idempotency_guard.complete(idem_scope, job_id, payload_hash, job_dict)
                    sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt_handle)
                    ws_hub.broadcast(
                        ["global"]
                        + ([f"session:{job_dict['session_id']}"] if job_dict.get("session_id") else [])
                        + ([f"wedding:{job_dict['wedding_id']}"] if job_dict.get("wedding_id") else []),
                        {"type": "job.status", "job_id": job_id, "status": "COMPLETED", "attempts": attempt},
                    )
                    return job_dict
                except (VersionConflictError, ValueError) as exc:
                    fail_at = _utc_iso()
                    job_dict["status"] = "FAILED"
                    job_dict["retryable"] = False
                    job_dict["error"] = str(exc)
                    job_dict["updated_at"] = fail_at
                    job_dict["history"].append({"status": "FAILED", "at": fail_at, "note": f"Non-retryable: {exc}"})
                    self._persist_job(job_dict)
                    idempotency_guard.complete(idem_scope, job_id, payload_hash, job_dict)
                    sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt_handle)
                    return job_dict
                except Exception as exc:
                    err_at = _utc_iso()
                    job_dict["error"] = str(exc)
                    job_dict["updated_at"] = err_at
                    if attempt < max_retries:
                        job_dict["status"] = "RETRYING"
                        job_dict["history"].append({"status": "RETRYING", "at": err_at, "note": str(exc)})
                        self._persist_job(job_dict)
                        time.sleep(backoff_base_seconds * (2 ** (attempt - 1)))
                    else:
                        job_dict["status"] = "FAILED"
                        job_dict["history"].append({"status": "FAILED", "at": err_at, "note": f"Exhausted retries: {exc}"})
                        self._persist_job(job_dict)
                        if self.dlq_url:
                            sqs.send_message(
                                QueueUrl=self.dlq_url,
                                MessageBody=json.dumps({"job": job_dict, "original_body": body}, default=str),
                            )
                            sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt_handle)
                        idempotency_guard.release(idem_scope, job_id)
                        return job_dict
        finally:
            stop_hb.set()
            hb_thread.join(timeout=1.0)
        return job_dict

    def poll_once(
        self,
        *,
        max_messages: int = 1,
        executor_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        if not self.queue_url:
            raise RuntimeError("SQS_QUEUE_URL is not configured.")
        resp = self._get_sqs().receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=max(1, min(10, max_messages)),
            WaitTimeSeconds=self.wait_time_seconds,
            VisibilityTimeout=self.visibility_timeout,
        )
        results: list[dict[str, Any]] = []
        for msg in resp.get("Messages", []):
            results.append(self.process_message(msg, executor_fn=executor_fn))
        return results


def get_job_queue_backend() -> JobQueueBackend:
    cfg = get_settings()
    if cfg.queue_backend == "sqs":
        return SQSJobQueueBackend()
    return LocalJobQueueBackend()
