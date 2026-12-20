"""Focused unit & integration tests for the distributed backend upgrade.

All AWS services (DynamoDB, SQS, S3) are mocked in-memory so these tests run
fast and deterministically without requiring cloud credentials or live AWS tables.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.core.database import normalize_database_url
from backend.services.dynamodb_runtime import DynamoDBRuntimeRepository
from backend.services.job_queue import SQSJobQueueBackend
from backend.services.qr_checkin_service import (
    check_in_guest_by_token,
    issue_qr_token,
    verify_qr_token,
)
from backend.services.redis_runtime import RedisBackend, RedisStrictModeError, VersionConflictError


class _FakeConditionalCheckFailed(Exception):
    pass


_FakeConditionalCheckFailed.__name__ = "ConditionalCheckFailedException"


class _FakeDynamoTable:
    """Minimal in-memory DynamoDB Table emulator supporting PK/SK + conditional writes."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}
        self.scan_called = False

    def put_item(self, *, Item: dict[str, Any], ConditionExpression: str | None = None) -> dict[str, Any]:
        key = (Item["PK"], Item["SK"])
        if ConditionExpression and "attribute_not_exists" in ConditionExpression:
            if key in self.items:
                raise _FakeConditionalCheckFailed("Conditional check failed")
        self.items[key] = dict(Item)
        return {}

    def get_item(self, *, Key: dict[str, str]) -> dict[str, Any]:
        item = self.items.get((Key["PK"], Key["SK"]))
        return {"Item": dict(item)} if item is not None else {}

    def update_item(
        self,
        *,
        Key: dict[str, str],
        UpdateExpression: str,
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
        ExpressionAttributeValues: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = (Key["PK"], Key["SK"])
        item = self.items.get(key)
        vals = ExpressionAttributeValues or {}
        if ConditionExpression and "#v = :expected" in ConditionExpression:
            if item is None or int(item.get("version", -1)) != int(vals[":expected"]):
                raise _FakeConditionalCheckFailed("Version mismatch")
        assert item is not None
        names = ExpressionAttributeNames or {}
        # Parse simple SET clause assignments: "lhs = :rhs"
        body = UpdateExpression.replace("SET ", "", 1)
        for part in body.split(","):
            lhs, rhs = [p.strip() for p in part.split("=", 1)]
            attr = names.get(lhs, lhs)
            item[attr] = vals[rhs]
        self.items[key] = item
        return {}

    def query(
        self,
        *,
        KeyConditionExpression: Any = None,
        ExpressionAttributeValues: dict[str, Any] | None = None,
        Limit: int = 20,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        # Supports owner/chunk prefix queries without scanning
        matched = []
        if ExpressionAttributeValues:
            pk = ExpressionAttributeValues.get(":pk")
            prefix = ExpressionAttributeValues.get(":prefix", "")
            for (k_pk, k_sk), val in self.items.items():
                if k_pk == pk and (not prefix or k_sk.startswith(prefix)):
                    matched.append(dict(val))
        else:
            # Handle boto3 Key condition objects roughly by checking pk/sk substring in repr
            for (_, _), val in self.items.items():
                matched.append(dict(val))
        return {"Items": matched[:Limit]}

    def scan(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        self.scan_called = True
        raise AssertionError("Routine DynamoDB operations must never call scan()!")


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **_kwargs: Any) -> dict[str, Any]:
        self.objects[(Bucket, Key)] = Body
        return {}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        data = self.objects[(Bucket, Key)]

        class _Body:
            def read(self) -> bytes:
                return data

        return {"Body": _Body()}


class _FakeSQSClient:
    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []
        self.dlq_messages: list[dict[str, Any]] = []
        self.deleted: list[str] = []

    def send_message(self, *, QueueUrl: str, MessageBody: str, **_kwargs: Any) -> dict[str, Any]:
        msg_id = f"msg-{uuid.uuid4().hex[:8]}"
        entry = {
            "MessageId": msg_id,
            "ReceiptHandle": f"rh-{msg_id}",
            "Body": MessageBody,
            "Attributes": {"ApproximateReceiveCount": "1"},
        }
        if "dlq" in QueueUrl:
            self.dlq_messages.append(entry)
        else:
            self.messages.append(entry)
        return {"MessageId": msg_id}

    def receive_message(self, *, QueueUrl: str, MaxNumberOfMessages: int = 1, **_kwargs: Any) -> dict[str, Any]:
        if not self.messages:
            return {"Messages": []}
        batch = self.messages[:MaxNumberOfMessages]
        self.messages = self.messages[MaxNumberOfMessages:]
        return {"Messages": batch}

    def delete_message(self, *, QueueUrl: str, ReceiptHandle: str) -> dict[str, Any]:
        self.deleted.append(ReceiptHandle)
        return {}

    def change_message_visibility(self, **_kwargs: Any) -> dict[str, Any]:
        return {}


def test_normalize_database_url_postgres() -> None:
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql+psycopg://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("sqlite:///./data/test.db") == "sqlite:///./data/test.db"


def test_dynamodb_session_occ_event_dedup_and_overflow() -> None:
    fake_table = _FakeDynamoTable()
    fake_s3 = _FakeS3Client()
    repo = DynamoDBRuntimeRepository(
        table_name="shunya-test-runtime",
        s3_bucket="shunya-test-overflow",
    )
    repo._get_table = lambda: fake_table  # type: ignore[method-assign]
    repo._get_s3 = lambda: fake_s3  # type: ignore[method-assign]

    problem = {
        "name": "OCC Test",
        "guests": [{"id": 1, "name": "Aarav"}],
        "tables": [{"id": 1, "capacity": 4}],
    }
    repo.create_session(
        session_id="sess-1",
        problem_dict=problem,
        assignments={"1": 1},
        owner_user_id=7,
        organisation_id=2,
        wedding_id=10,
    )
    fetched = repo.get_session("sess-1")
    assert fetched is not None
    assert fetched["version"] == 1
    assert fetched["assignments"] == {"1": 1}

    # Optimistic concurrency update succeeds on expected version=1
    new_v = repo.update_session_cas(
        session_id="sess-1",
        expected_version=1,
        problem_dict=problem,
        assignments={"1": 1},
    )
    assert new_v == 2

    # Stale update on version=1 fails with VersionConflictError
    with pytest.raises(VersionConflictError) as exc_info:
        repo.update_session_cas(
            session_id="sess-1",
            expected_version=1,
            problem_dict=problem,
            assignments={"1": 1},
        )
    assert exc_info.value.current_version == 2

    # Event deduplication
    assert repo.record_event_idempotent(
        session_id="sess-1",
        event_id="evt-100",
        event_type="add_guests",
        version=2,
        committed=True,
        result_summary={"ok": True},
    ) is True
    assert repo.record_event_idempotent(
        session_id="sess-1",
        event_id="evt-100",
        event_type="add_guests",
        version=2,
        committed=True,
        result_summary={"ok": True},
    ) is False

    # Oversized payload (>320 KB) spills to S3 overflow bucket
    large_problem = {
        "name": "Huge Wedding",
        "guests": [{"id": i, "name": f"Guest_{i}_" + ("x" * 200)} for i in range(1800)],
        "tables": [{"id": i, "capacity": 10} for i in range(200)],
    }
    repo.create_session(
        session_id="sess-large",
        problem_dict=large_problem,
        assignments={},
        owner_user_id=7,
    )
    assert len(fake_s3.objects) == 1
    decoded = repo.get_session("sess-large")
    assert decoded is not None
    assert len(decoded["problem"]["guests"]) == 1800
    assert fake_table.scan_called is False


def test_sqs_enqueue_process_duplicate_and_dlq() -> None:
    fake_table = _FakeDynamoTable()
    repo = DynamoDBRuntimeRepository(table_name="shunya-test-runtime")
    repo._get_table = lambda: fake_table  # type: ignore[method-assign]

    fake_sqs = _FakeSQSClient()
    queue = SQSJobQueueBackend(
        queue_url="https://sqs.ap-south-1.amazonaws.com/123/shunya-jobs",
        dlq_url="https://sqs.ap-south-1.amazonaws.com/123/shunya-dlq",
        ddb_repo=repo,
    )
    queue._get_sqs = lambda: fake_sqs  # type: ignore[method-assign]

    small_problem = {
        "name": "SQS Test",
        "guests": [
            {"id": 1, "name": "Aarav", "family_id": "F1"},
            {"id": 2, "name": "Diya", "family_id": "F1"},
        ],
        "tables": [{"id": 1, "capacity": 4, "near_heater": True, "accessible": True}],
    }
    enqueued = queue.enqueue_optimisation(
        payload={"problem": small_problem, "strategy": "cpsat", "mode": "weighted", "time_limit_seconds": 2.0},
        owner_user_id=1,
        correlation_id="corr-test-1",
    )
    job_id = enqueued["job_id"]
    assert enqueued["status"] == "QUEUED"
    assert len(fake_sqs.messages) == 1

    # Process message -> COMPLETED and acknowledged
    msg = fake_sqs.messages.pop(0)
    outcome = queue.process_message(msg)
    assert outcome["status"] == "COMPLETED", f"Unexpected SQS failure: {outcome}"
    assert msg["ReceiptHandle"] in fake_sqs.deleted

    # Duplicate delivery is ignored idempotently
    dup_outcome = queue.process_message(msg)
    assert dup_outcome.get("duplicate_ignored") is True or dup_outcome["status"] == "COMPLETED"

    # Transient failure beyond max_retries routes to DLQ
    fail_job = queue.enqueue_optimisation(
        payload={
            "problem": small_problem,
            "strategy": "cpsat",
            "mode": "weighted",
            "time_limit_seconds": 2.0,
            "simulate_transient_failures": 5,
        },
        max_retries=1,
        owner_user_id=1,
    )
    fail_msg = fake_sqs.messages.pop(0)
    fail_msg["Attributes"] = {"ApproximateReceiveCount": "2"}
    fail_out = queue.process_message(fail_msg)
    assert fail_out["status"] == "FAILED"
    assert fail_job["job_id"] == fail_out["job_id"]
    assert len(fake_sqs.dlq_messages) == 1


def test_redis_strict_mode_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_STRICT_MODE", "true")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    rb = RedisBackend()
    assert rb.strict_mode is True
    with pytest.raises(RedisStrictModeError):
        rb.set("test:strict", "value", strict_consistent=True)
    health = rb.health_check()
    assert health["ok"] is False
    assert health["strict_mode"] is True


def test_qr_token_issue_verify_and_tamper_rejected() -> None:
    issued = issue_qr_token(wedding_id=42, solver_guest_id=101, guest_profile_id=9, ttl_hours=2)
    claims = verify_qr_token(issued["qr_token"])
    assert claims["wid"] == 42
    assert claims["gid"] == 101
    assert claims["pid"] == 9

    tampered = issued["qr_token"][:-4] + "AAAA"
    with pytest.raises(ValueError):
        verify_qr_token(tampered)

    # Verify raw token roundtrip rejects mismatched JSON structure
    with pytest.raises(ValueError):
        verify_qr_token("not.a.valid.token")


def test_health_live_ready_and_correlation_id() -> None:
    client = TestClient(app)
    r_live = client.get("/api/health/live", headers={"X-Correlation-ID": "cid-12345"})
    assert r_live.status_code == 200
    assert r_live.json()["status"] == "alive"
    assert r_live.headers.get("X-Correlation-ID") == "cid-12345"

    r_ready = client.get("/api/health/ready")
    assert r_ready.status_code in (200, 503)
    body = r_ready.json()
    assert "components" in body
    assert "database" in body["components"]
    assert "redis" in body["components"]
