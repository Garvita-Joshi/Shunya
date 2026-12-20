"""DynamoDB operational runtime repository for sessions, events, OCC, deduplication, and job state."""

from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any, Optional

from backend.core.config import get_settings
from backend.services.redis_runtime import VersionConflictError, _utc_iso

logger = logging.getLogger("shunya.dynamodb")

# Safe margin under DynamoDB's 400 KB item size limit
_DYNAMODB_SAFE_BYTES = 320_000
_CHUNK_CHAR_SIZE = 240_000


class DynamoDBRuntimeUnavailable(RuntimeError):
    """Raised when DynamoDB runtime is explicitly enabled but unreachable/misconfigured."""


class DuplicateRuntimeEventError(Exception):
    """Raised when an event_id has already been recorded for a session."""


class DynamoDBRuntimeRepository:
    """
    Single-table DynamoDB repository with explicit PK/SK access patterns (zero table scans):
      - Session meta:       PK = SESSION#<session_id>, SK = META
      - Large plan chunks:  PK = SESSION#<session_id>, SK = CHUNK#<0000..>
      - Session events:     PK = SESSION#<session_id>, SK = EVENT#<event_id>
      - Job metadata:       PK = JOB#<job_id>,         SK = META
      - Owner job lookup:   PK = OWNER#<user_id>,      SK = JOB#<created_at>#<job_id>
    """

    def __init__(
        self,
        *,
        table_name: str | None = None,
        region_name: str | None = None,
        endpoint_url: str | None = None,
        s3_bucket: str | None = None,
        ttl_seconds: int | None = None,
        ddb_resource: Any = None,
        s3_client: Any = None,
    ) -> None:
        cfg = get_settings()
        self.table_name = table_name or cfg.dynamodb_table_name
        self.region_name = region_name or cfg.aws_region
        self.endpoint_url = endpoint_url if endpoint_url is not None else (cfg.dynamodb_endpoint_url or None)
        self.s3_bucket = s3_bucket if s3_bucket is not None else (cfg.s3_overflow_bucket or None)
        self.ttl_seconds = ttl_seconds or cfg.dynamodb_ttl_seconds
        self._ddb = ddb_resource
        self._s3 = s3_client
        self._table: Any = None

    def _get_table(self) -> Any:
        if self._table is not None:
            return self._table
        import boto3

        if self._ddb is None:
            kwargs: dict[str, Any] = {"region_name": self.region_name}
            if self.endpoint_url:
                kwargs["endpoint_url"] = self.endpoint_url
            self._ddb = boto3.resource("dynamodb", **kwargs)
        self._table = self._ddb.Table(self.table_name)
        return self._table

    def _get_s3(self) -> Any:
        if self._s3 is not None:
            return self._s3
        import boto3

        kwargs: dict[str, Any] = {"region_name": self.region_name}
        if self.endpoint_url:
            kwargs["endpoint_url"] = self.endpoint_url
        self._s3 = boto3.client("s3", **kwargs)
        return self._s3

    def _ttl_epoch(self, extra_seconds: int | None = None) -> int:
        return int(time.time()) + int(extra_seconds or self.ttl_seconds)

    def _encode_session_payload(self, session_id: str, version: int, problem_dict: dict[str, Any], assignments: dict[str, int]) -> dict[str, Any]:
        blob = json.dumps({"problem": problem_dict, "assignments": assignments}, separators=(",", ":"))
        raw_bytes = len(blob.encode("utf-8"))
        if raw_bytes <= _DYNAMODB_SAFE_BYTES:
            return {"payload_mode": "inline", "payload_json": blob, "chunk_count": 0}

        if self.s3_bucket:
            key = f"sessions/{session_id}/v{version}_{uuid.uuid4().hex[:8]}.json"
            self._get_s3().put_object(
                Bucket=self.s3_bucket,
                Key=key,
                Body=blob.encode("utf-8"),
                ContentType="application/json",
            )
            return {"payload_mode": "s3", "s3_bucket": self.s3_bucket, "s3_key": key, "chunk_count": 0}

        # Deterministic multi-item chunking in DynamoDB when S3 overflow is not configured
        chunks = [blob[i : i + _CHUNK_CHAR_SIZE] for i in range(0, len(blob), _CHUNK_CHAR_SIZE)]
        table = self._get_table()
        ttl = self._ttl_epoch()
        for idx, ch in enumerate(chunks):
            table.put_item(
                Item={
                    "PK": f"SESSION#{session_id}",
                    "SK": f"CHUNK#v{version}#{idx:04d}",
                    "chunk_data": ch,
                    "ttl": ttl,
                }
            )
        return {"payload_mode": "chunked", "chunk_count": len(chunks), "chunk_version": version}

    def _decode_session_payload(self, item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, int]]:
        mode = item.get("payload_mode", "inline")
        if mode == "inline":
            parsed = json.loads(item["payload_json"])
            return parsed["problem"], parsed["assignments"]
        if mode == "s3":
            obj = self._get_s3().get_object(Bucket=item["s3_bucket"], Key=item["s3_key"])
            parsed = json.loads(obj["Body"].read().decode("utf-8"))
            return parsed["problem"], parsed["assignments"]
        if mode == "chunked":
            session_id = item["session_id"]
            cver = int(item.get("chunk_version", item["version"]))
            count = int(item["chunk_count"])
            table = self._get_table()
            parts: list[str] = []
            for idx in range(count):
                resp = table.get_item(Key={"PK": f"SESSION#{session_id}", "SK": f"CHUNK#v{cver}#{idx:04d}"})
                c_item = resp.get("Item")
                if not c_item:
                    raise DynamoDBRuntimeUnavailable(f"Missing session chunk {idx} for {session_id}")
                parts.append(c_item["chunk_data"])
            parsed = json.loads("".join(parts))
            return parsed["problem"], parsed["assignments"]
        raise DynamoDBRuntimeUnavailable(f"Unsupported payload_mode '{mode}'")

    def create_session(
        self,
        *,
        session_id: str,
        problem_dict: dict[str, Any],
        assignments: dict[str, int],
        owner_user_id: int | None = None,
        organisation_id: int | None = None,
        wedding_id: int | None = None,
    ) -> dict[str, Any]:
        table = self._get_table()
        encoded = self._encode_session_payload(session_id, 1, problem_dict, assignments)
        item: dict[str, Any] = {
            "PK": f"SESSION#{session_id}",
            "SK": "META",
            "entity_type": "SESSION",
            "session_id": session_id,
            "version": 1,
            "owner_user_id": owner_user_id,
            "organisation_id": organisation_id,
            "wedding_id": wedding_id,
            "updated_at": _utc_iso(),
            "ttl": self._ttl_epoch(),
            **encoded,
        }
        table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(PK) AND attribute_not_exists(SK)",
        )
        return item

    def get_session(self, session_id: str) -> Optional[dict[str, Any]]:
        table = self._get_table()
        resp = table.get_item(Key={"PK": f"SESSION#{session_id}", "SK": "META"})
        item = resp.get("Item")
        if not item:
            return None
        problem_dict, assignments = self._decode_session_payload(item)
        return {
            "session_id": item["session_id"],
            "version": int(item["version"]),
            "owner_user_id": item.get("owner_user_id"),
            "organisation_id": item.get("organisation_id"),
            "wedding_id": item.get("wedding_id"),
            "updated_at": item.get("updated_at"),
            "problem": problem_dict,
            "assignments": assignments,
        }

    def update_session_cas(
        self,
        *,
        session_id: str,
        expected_version: int,
        problem_dict: dict[str, Any],
        assignments: dict[str, int],
    ) -> int:
        """Atomically update session state iff DynamoDB version == expected_version."""
        table = self._get_table()
        next_version = expected_version + 1
        encoded = self._encode_session_payload(session_id, next_version, problem_dict, assignments)

        expr_names = {"#v": "version", "#u": "updated_at", "#t": "ttl", "#pm": "payload_mode"}
        expr_vals: dict[str, Any] = {
            ":expected": expected_version,
            ":next_v": next_version,
            ":now": _utc_iso(),
            ":ttl": self._ttl_epoch(),
            ":pm": encoded["payload_mode"],
        }
        set_clauses = ["#v = :next_v", "#u = :now", "#t = :ttl", "#pm = :pm"]
        if encoded["payload_mode"] == "inline":
            set_clauses.append("payload_json = :pj")
            expr_vals[":pj"] = encoded["payload_json"]
        elif encoded["payload_mode"] == "s3":
            set_clauses.extend(["s3_bucket = :sb", "s3_key = :sk"])
            expr_vals[":sb"] = encoded["s3_bucket"]
            expr_vals[":sk"] = encoded["s3_key"]
        elif encoded["payload_mode"] == "chunked":
            set_clauses.extend(["chunk_count = :cc", "chunk_version = :cv"])
            expr_vals[":cc"] = encoded["chunk_count"]
            expr_vals[":cv"] = encoded["chunk_version"]

        try:
            table.update_item(
                Key={"PK": f"SESSION#{session_id}", "SK": "META"},
                UpdateExpression="SET " + ", ".join(set_clauses),
                ConditionExpression="#v = :expected",
                ExpressionAttributeNames=expr_names,
                ExpressionAttributeValues=expr_vals,
            )
        except Exception as exc:
            if exc.__class__.__name__ == "ConditionalCheckFailedException" or "ConditionalCheckFailed" in str(exc):
                current = self.get_session(session_id)
                cur_ver = int(current["version"]) if current else -1
                raise VersionConflictError(expected_version, cur_ver, resource=f"dynamodb:session:{session_id}") from exc
            raise
        return next_version

    def record_event_idempotent(
        self,
        *,
        session_id: str,
        event_id: str,
        event_type: str,
        version: int,
        committed: bool,
        result_summary: dict[str, Any],
    ) -> bool:
        """Persist a reallocation event record atomically; returns False if event_id already exists."""
        table = self._get_table()
        try:
            table.put_item(
                Item={
                    "PK": f"SESSION#{session_id}",
                    "SK": f"EVENT#{event_id}",
                    "entity_type": "EVENT",
                    "session_id": session_id,
                    "event_id": event_id,
                    "event_type": event_type,
                    "version": version,
                    "committed": committed,
                    "summary_json": json.dumps(result_summary, default=str),
                    "created_at": _utc_iso(),
                    "ttl": self._ttl_epoch(),
                },
                ConditionExpression="attribute_not_exists(PK) AND attribute_not_exists(SK)",
            )
            return True
        except Exception as exc:
            if exc.__class__.__name__ == "ConditionalCheckFailedException" or "ConditionalCheckFailed" in str(exc):
                return False
            raise

    def get_event_record(self, session_id: str, event_id: str) -> Optional[dict[str, Any]]:
        table = self._get_table()
        resp = table.get_item(Key={"PK": f"SESSION#{session_id}", "SK": f"EVENT#{event_id}"})
        item = resp.get("Item")
        if not item:
            return None
        return {
            "session_id": item["session_id"],
            "event_id": item["event_id"],
            "event_type": item["event_type"],
            "version": int(item["version"]),
            "committed": bool(item["committed"]),
            "summary": json.loads(item["summary_json"]),
            "created_at": item["created_at"],
        }

    def put_job(self, job_dict: dict[str, Any]) -> None:
        table = self._get_table()
        job_id = str(job_dict["job_id"])
        blob = json.dumps(job_dict, default=str)
        ttl = self._ttl_epoch()
        item: dict[str, Any] = {
            "PK": f"JOB#{job_id}",
            "SK": "META",
            "entity_type": "JOB",
            "job_id": job_id,
            "status": job_dict.get("status", "PENDING"),
            "owner_user_id": job_dict.get("owner_user_id"),
            "organisation_id": job_dict.get("organisation_id"),
            "wedding_id": job_dict.get("wedding_id"),
            "session_id": job_dict.get("session_id"),
            "updated_at": job_dict.get("updated_at", _utc_iso()),
            "ttl": ttl,
        }
        if len(blob.encode("utf-8")) <= _DYNAMODB_SAFE_BYTES:
            item["job_json"] = blob
        else:
            slim = {k: v for k, v in job_dict.items() if k != "result"}
            item["job_json"] = json.dumps(slim, default=str)
            if self.s3_bucket and job_dict.get("result") is not None:
                key = f"jobs/{job_id}/result.json"
                self._get_s3().put_object(
                    Bucket=self.s3_bucket,
                    Key=key,
                    Body=json.dumps(job_dict["result"], default=str).encode("utf-8"),
                    ContentType="application/json",
                )
                item["result_s3_bucket"] = self.s3_bucket
                item["result_s3_key"] = key

        table.put_item(Item=item)
        owner_id = job_dict.get("owner_user_id")
        if owner_id is not None:
            table.put_item(
                Item={
                    "PK": f"OWNER#{owner_id}",
                    "SK": f"JOB#{job_dict.get('created_at', _utc_iso())}#{job_id}",
                    "job_id": job_id,
                    "status": item["status"],
                    "ttl": ttl,
                }
            )

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        table = self._get_table()
        resp = table.get_item(Key={"PK": f"JOB#{job_id}", "SK": "META"})
        item = resp.get("Item")
        if not item:
            return None
        job_data = json.loads(item["job_json"])
        if item.get("result_s3_bucket") and item.get("result_s3_key"):
            obj = self._get_s3().get_object(Bucket=item["result_s3_bucket"], Key=item["result_s3_key"])
            job_data["result"] = json.loads(obj["Body"].read().decode("utf-8"))
        return job_data

    def list_jobs_by_owner(self, owner_user_id: int, limit: int = 20) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Key

        table = self._get_table()
        resp = table.query(
            KeyConditionExpression=Key("PK").eq(f"OWNER#{owner_user_id}") & Key("SK").begins_with("JOB#"),
            ScanIndexForward=False,
            Limit=limit,
        )
        return resp.get("Items", [])

    def health_check(self) -> dict[str, Any]:
        table = self._get_table()
        status = table.table_status
        return {"status": "ok", "table": self.table_name, "table_status": status}


_ddb_repo_singleton: DynamoDBRuntimeRepository | None = None


def get_dynamodb_repository() -> Optional[DynamoDBRuntimeRepository]:
    global _ddb_repo_singleton
    cfg = get_settings()
    if cfg.runtime_backend != "dynamodb":
        return None
    if _ddb_repo_singleton is None:
        _ddb_repo_singleton = DynamoDBRuntimeRepository()
    return _ddb_repo_singleton
