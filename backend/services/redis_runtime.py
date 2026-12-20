"""Redis-compatible distributed caching, optimistic concurrency, idempotency, job lifecycle, and WebSocket fan-out."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict, defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from fastapi import WebSocket

logger = logging.getLogger("shunya.runtime")

SOLVER_VERSION = "shaadi-solver-v0.4"


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(obj: Any) -> str:
    """Serialize any JSON-compatible object deterministically for hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def compute_payload_hash(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


class VersionConflictError(Exception):
    """Raised when optimistic concurrency version check fails."""

    def __init__(self, expected_version: int, current_version: int, resource: str = "seating") -> None:
        self.expected_version = expected_version
        self.current_version = current_version
        self.resource = resource
        super().__init__(
            f"Version conflict on {resource}: expected v{expected_version}, but current state is v{current_version}. Refresh and retry."
        )


class IdempotencyConflictError(Exception):
    """Raised when an Idempotency-Key is in progress or reused with a different payload."""

    def __init__(self, detail: str, status_code: int = 422, code: str = "IDEMPOTENCY_CONFLICT") -> None:
        self.detail = detail
        self.status_code = status_code
        self.code = code
        super().__init__(detail)


class RedisStrictModeError(RuntimeError):
    """Raised when REDIS_STRICT_MODE=true and Redis is unavailable for consistency-critical ops."""


class RedisBackend:
    """
    Unified Redis-compatible key/value, TTL, CAS, and pub/sub store.

    Connects to a real Redis server when `REDIS_URL` is reachable and `redis-py` is installed;
    otherwise uses a thread-safe in-memory Redis-semantic store unless `REDIS_STRICT_MODE=true`.
    """

    def __init__(self, max_cache_entries: int = 256) -> None:
        self._lock = threading.RLock()
        self._kv: dict[str, tuple[str, Optional[float]]] = {}
        self._lru_cache: OrderedDict[str, tuple[str, Optional[float]]] = OrderedDict()
        self._max_cache_entries = max_cache_entries
        self._redis_client: Any = None
        self._mode = "in_memory_fallback"
        self._redis_url = os.environ.get("REDIS_URL", "").strip()
        self._strict_mode = os.environ.get("REDIS_STRICT_MODE", "").strip().lower() in {"1", "true", "yes", "on"}
        self._try_connect_redis()

    def _try_connect_redis(self) -> None:
        if not self._redis_url:
            if self._strict_mode:
                logger.error("REDIS_STRICT_MODE=true but REDIS_URL is not configured.")
            return
        try:
            import redis  # type: ignore

            client = redis.Redis.from_url(self._redis_url, decode_responses=True, socket_connect_timeout=1.5)
            if client.ping():
                self._redis_client = client
                self._mode = "redis"
                logger.info("Connected to Redis backend at %s", self._redis_url)
        except Exception as exc:
            logger.warning("Redis unavailable (%s); mode=%s", exc, "strict_error" if self._strict_mode else "in_memory_fallback")
            self._redis_client = None
            self._mode = "in_memory_fallback"

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def strict_mode(self) -> bool:
        return self._strict_mode

    def ensure_strict_ready(self) -> None:
        if self._strict_mode and self._redis_client is None:
            raise RedisStrictModeError("Distributed Redis is required (REDIS_STRICT_MODE=true) but unavailable.")

    def publish(self, channel: str, message: str) -> int:
        if self._redis_client is not None:
            try:
                return int(self._redis_client.publish(channel, message))
            except Exception as exc:
                if self._strict_mode:
                    raise RedisStrictModeError(f"Redis publish failed in strict mode: {exc}") from exc
                logger.warning("Redis publish failed; falling back to local broadcast: %s", exc)
        elif self._strict_mode:
            raise RedisStrictModeError("Redis publish unavailable in strict mode.")
        return 0

    def health_check(self) -> dict[str, Any]:
        if self._redis_client is not None:
            try:
                self._redis_client.ping()
                return {"ok": True, "status": "ok", "mode": "redis", "strict_mode": self._strict_mode}
            except Exception as exc:
                return {"ok": False, "status": "error", "mode": "redis", "strict_mode": self._strict_mode, "detail": str(exc)}
        if self._strict_mode:
            return {"ok": False, "status": "error", "mode": "unavailable", "strict_mode": True}
        return {"ok": True, "status": "ok", "mode": self._mode, "strict_mode": False}

    def _purge_expired_locked(self) -> None:
        now = time.monotonic()
        expired_kv = [k for k, (_, exp) in self._kv.items() if exp is not None and exp <= now]
        for k in expired_kv:
            del self._kv[k]
        expired_cache = [k for k, (_, exp) in self._lru_cache.items() if exp is not None and exp <= now]
        for k in expired_cache:
            del self._lru_cache[k]

    def get(self, key: str, *, strict_consistent: bool = False) -> Optional[str]:
        if strict_consistent:
            self.ensure_strict_ready()
        if self._redis_client is not None:
            try:
                return self._redis_client.get(key)
            except Exception as exc:
                if strict_consistent and self._strict_mode:
                    raise RedisStrictModeError(f"Redis get failed in strict mode: {exc}") from exc
        with self._lock:
            self._purge_expired_locked()
            if key in self._lru_cache:
                val, _ = self._lru_cache[key]
                self._lru_cache.move_to_end(key)
                return val
            item = self._kv.get(key)
            return item[0] if item else None

    def set(
        self,
        key: str,
        value: str,
        ex: Optional[int] = None,
        nx: bool = False,
        cache_lru: bool = False,
        strict_consistent: bool = False,
    ) -> bool:
        if strict_consistent:
            self.ensure_strict_ready()
        if self._redis_client is not None:
            try:
                res = self._redis_client.set(key, value, ex=ex, nx=nx)
                return bool(res)
            except Exception as exc:
                if strict_consistent and self._strict_mode:
                    raise RedisStrictModeError(f"Redis set failed in strict mode: {exc}") from exc
        with self._lock:
            self._purge_expired_locked()
            if nx and (key in self._kv or key in self._lru_cache):
                return False
            exp = (time.monotonic() + ex) if ex is not None else None
            if cache_lru:
                self._lru_cache[key] = (value, exp)
                self._lru_cache.move_to_end(key)
                while len(self._lru_cache) > self._max_cache_entries:
                    self._lru_cache.popitem(last=False)
            else:
                self._kv[key] = (value, exp)
            return True

    def delete(self, key: str) -> None:
        if self._redis_client is not None:
            try:
                self._redis_client.delete(key)
            except Exception:
                pass
        with self._lock:
            self._kv.pop(key, None)
            self._lru_cache.pop(key, None)

    def clear_prefix(self, prefix: str) -> int:
        cleared = 0
        if self._redis_client is not None:
            try:
                keys = list(self._redis_client.scan_iter(match=f"{prefix}*"))
                if keys:
                    cleared = int(self._redis_client.delete(*keys))
            except Exception:
                pass
        with self._lock:
            kv_keys = [k for k in self._kv if k.startswith(prefix)]
            cache_keys = [k for k in self._lru_cache if k.startswith(prefix)]
            for k in kv_keys:
                del self._kv[k]
            for k in cache_keys:
                del self._lru_cache[k]
            return max(cleared, len(kv_keys) + len(cache_keys))

    def count_prefix(self, prefix: str) -> int:
        with self._lock:
            self._purge_expired_locked()
            return sum(1 for k in self._kv if k.startswith(prefix)) + sum(
                1 for k in self._lru_cache if k.startswith(prefix)
            )


class OptimisationResultCache:
    """Cache-aside result store keyed by canonical problem + constraints + previous state + solver version."""

    PREFIX = "shunya:opt_cache:"

    def __init__(self, store: RedisBackend, default_ttl_seconds: int = 300) -> None:
        self._store = store
        self._default_ttl = default_ttl_seconds
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.stores = 0

    @staticmethod
    def build_key(operation: str, problem_dict: dict[str, Any], params: dict[str, Any]) -> str:
        digest = compute_payload_hash(
            {
                "solver_version": SOLVER_VERSION,
                "operation": operation,
                "problem": problem_dict,
                "params": params,
            }
        )
        return f"{OptimisationResultCache.PREFIX}{operation}:{digest}"

    def get(self, key: str) -> Optional[dict[str, Any]]:
        raw = self._store.get(key)
        with self._lock:
            if raw is None:
                self.misses += 1
                return None
            self.hits += 1
        return json.loads(raw)

    def put(self, key: str, result: dict[str, Any], ttl_seconds: Optional[int] = None) -> None:
        self._store.set(
            key,
            json.dumps(result),
            ex=ttl_seconds or self._default_ttl,
            cache_lru=True,
        )
        with self._lock:
            self.stores += 1

    def clear(self) -> int:
        return self._store.clear_prefix(self.PREFIX)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            return {
                "backend_mode": self._store.mode,
                "solver_version": SOLVER_VERSION,
                "hits": self.hits,
                "misses": self.misses,
                "stores": self.stores,
                "hit_rate_pct": round((self.hits / total) * 100, 1) if total > 0 else 0.0,
                "cached_entries": self._store.count_prefix(self.PREFIX),
                "ttl_seconds": self._default_ttl,
            }


class IdempotencyGuard:
    """
    Request idempotency layer implementing:
    - Idempotency-Key tracking (PENDING -> COMPLETED / FAILED)
    - Duplicate request detection and safe replay
    - Rejection when an identical key is reused with a different payload
    """

    PREFIX = "shunya:idem:"

    def __init__(self, store: RedisBackend, ttl_seconds: int = 3600) -> None:
        self._store = store
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self.replays_served = 0
        self.mismatch_rejections = 0

    def _redis_key(self, scope: str, key: str) -> str:
        return f"{self.PREFIX}{scope}:{key}"

    def acquire(self, scope: str, key: Optional[str], payload_obj: Any) -> tuple[Optional[dict[str, Any]], Optional[str]]:
        """
        Check idempotency before executing a mutating operation.

        Returns `(cached_response, payload_hash)`:
        - `(dict, payload_hash)` on safe duplicate replay
        - `(None, payload_hash)` when lock acquired for first execution
        - `(None, None)` when no key was supplied
        """
        if not key or not key.strip():
            return None, None
        clean_key = key.strip()
        rkey = self._redis_key(scope, clean_key)
        payload_hash = compute_payload_hash(payload_obj)

        with self._lock:
            existing_raw = self._store.get(rkey, strict_consistent=self._store.strict_mode)
            if existing_raw is not None:
                record = json.loads(existing_raw)
                if record.get("payload_hash") != payload_hash:
                    self.mismatch_rejections += 1
                    raise IdempotencyConflictError(
                        detail=f"Idempotency-Key '{clean_key}' cannot be reused with a different request payload.",
                        status_code=422,
                        code="IDEMPOTENCY_PAYLOAD_MISMATCH",
                    )
                if record.get("status") == "PENDING":
                    raise IdempotencyConflictError(
                        detail=f"Request with Idempotency-Key '{clean_key}' is already in progress.",
                        status_code=409,
                        code="IDEMPOTENCY_IN_PROGRESS",
                    )
                if record.get("status") == "COMPLETED":
                    self.replays_served += 1
                    replayed = copy.deepcopy(record["response"])
                    replayed["idempotent_replay"] = True
                    return replayed, payload_hash

            pending_rec = {
                "status": "PENDING",
                "payload_hash": payload_hash,
                "created_at": _utc_iso(),
            }
            acquired = self._store.set(
                rkey,
                json.dumps(pending_rec),
                ex=self._ttl,
                nx=True,
                strict_consistent=self._store.strict_mode,
            )
            if not acquired:
                raise IdempotencyConflictError(
                    detail=f"Request with Idempotency-Key '{clean_key}' is already in progress.",
                    status_code=409,
                    code="IDEMPOTENCY_IN_PROGRESS",
                )
            return None, payload_hash

    def complete(self, scope: str, key: Optional[str], payload_hash: Optional[str], response: dict[str, Any]) -> None:
        if not key or not payload_hash:
            return
        rkey = self._redis_key(scope, key.strip())
        completed_rec = {
            "status": "COMPLETED",
            "payload_hash": payload_hash,
            "response": response,
            "completed_at": _utc_iso(),
        }
        self._store.set(
            rkey,
            json.dumps(completed_rec),
            ex=self._ttl,
            strict_consistent=self._store.strict_mode,
        )

    def release(self, scope: str, key: Optional[str]) -> None:
        """Clear pending lock if validation/concurrency failed before commit so client may retry safely."""
        if not key:
            return
        self._store.delete(self._redis_key(scope, key.strip()))

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "tracked_keys": self._store.count_prefix(self.PREFIX),
                "replays_served": self.replays_served,
                "payload_mismatch_rejections": self.mismatch_rejections,
                "ttl_seconds": self._ttl,
            }


@dataclass
class JobRecord:
    """Tracked background optimisation job lifecycle (PENDING -> RUNNING -> RETRYING -> COMPLETED/FAILED -> DEAD_LETTER)."""

    job_id: str
    job_type: str
    status: str = "PENDING"
    attempts: int = 0
    max_retries: int = 3
    expected_version: Optional[int] = None
    committed_version: Optional[int] = None
    owner_user_id: Optional[int] = None
    organisation_id: Optional[int] = None
    wedding_id: Optional[int] = None
    session_id: Optional[str] = None
    error: Optional[str] = None
    retryable: bool = True
    created_at: str = field(default_factory=_utc_iso)
    updated_at: str = field(default_factory=_utc_iso)
    result: Optional[dict[str, Any]] = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def transition(self, next_status: str, note: str = "") -> None:
        self.status = next_status
        self.updated_at = _utc_iso()
        self.history.append({"status": next_status, "at": self.updated_at, "note": note})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FaultTolerantJobManager:
    """Manages async optimisation jobs with exponential-backoff retries, version guard, and Dead Letter Queue."""

    def __init__(self, max_workers: int | None = None) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self._dlq: deque[dict[str, Any]] = deque(maxlen=100)
        raw_workers = os.environ.get("SHUNYA_MAX_JOB_WORKERS", "").strip()
        workers = max(1, int(raw_workers)) if raw_workers.isdigit() else (max_workers or 2)
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="shunya-job")

    def submit(
        self,
        *,
        job_type: str,
        fn: Callable[[JobRecord], dict[str, Any]],
        max_retries: int = 3,
        expected_version: Optional[int] = None,
        owner_user_id: Optional[int] = None,
        organisation_id: Optional[int] = None,
        wedding_id: Optional[int] = None,
        session_id: Optional[str] = None,
        backoff_base_seconds: float = 0.05,
        on_update: Optional[Callable[[JobRecord], None]] = None,
    ) -> JobRecord:
        job = JobRecord(
            job_id=f"job-{uuid.uuid4().hex[:10]}",
            job_type=job_type,
            max_retries=max(1, max_retries),
            expected_version=expected_version,
            owner_user_id=owner_user_id,
            organisation_id=organisation_id,
            wedding_id=wedding_id,
            session_id=session_id,
        )
        job.transition("PENDING", "Queued for execution")
        with self._lock:
            self._jobs[job.job_id] = job

        def _runner() -> None:
            for attempt in range(1, job.max_retries + 1):
                with self._lock:
                    job.attempts = attempt
                    job.transition("RUNNING", f"Attempt {attempt}/{job.max_retries}")
                if on_update:
                    on_update(job)
                try:
                    res = fn(job)
                    with self._lock:
                        job.result = res
                        job.transition("COMPLETED", f"Completed cleanly on attempt {attempt}")
                    if on_update:
                        on_update(job)
                    return
                except VersionConflictError as exc:
                    with self._lock:
                        job.retryable = False
                        job.error = str(exc)
                        job.transition("FAILED", "Stale version detected before commit (non-retryable)")
                    if on_update:
                        on_update(job)
                    return
                except ValueError as exc:
                    # Mathematical / input infeasibility should NOT retry pointlessly
                    with self._lock:
                        job.retryable = False
                        job.error = str(exc)
                        job.transition("FAILED", "Non-retryable problem constraint/input failure")
                    if on_update:
                        on_update(job)
                    return
                except Exception as exc:
                    with self._lock:
                        job.error = str(exc)
                        if attempt < job.max_retries:
                            job.transition("RETRYING", f"Transient failure ({exc}); scheduling backoff")
                        else:
                            job.transition("FAILED", f"Exhausted {job.max_retries} retries: {exc}")
                            job.transition("DEAD_LETTER", "Moved to Dead Letter Queue after retry exhaustion")
                            self._dlq.append(
                                {
                                    "job_id": job.job_id,
                                    "job_type": job.job_type,
                                    "attempts": job.attempts,
                                    "error": job.error,
                                    "dead_lettered_at": _utc_iso(),
                                }
                            )
                    if on_update:
                        on_update(job)
                    if attempt < job.max_retries:
                        time.sleep(backoff_base_seconds * (2 ** (attempt - 1)))

        self._executor.submit(_runner)
        return job

    def get(self, job_id: str) -> Optional[JobRecord]:
        with self._lock:
            return self._jobs.get(job_id)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            counts: dict[str, int] = defaultdict(int)
            recent = list(self._jobs.values())[-20:]
            for j in self._jobs.values():
                counts[j.status] += 1
            return {
                "total_jobs": len(self._jobs),
                "by_status": dict(counts),
                "dead_letter_count": len(self._dlq),
                "dead_letter_queue": list(self._dlq),
                "recent_jobs": [
                    {
                        "job_id": j.job_id,
                        "job_type": j.job_type,
                        "status": j.status,
                        "attempts": j.attempts,
                        "max_retries": j.max_retries,
                        "error": j.error,
                        "updated_at": j.updated_at,
                    }
                    for j in reversed(recent)
                ],
            }


class SeatingWebSocketHub:
    """Real-time WebSocket pub/sub hub supporting cross-instance fan-out via Redis Pub/Sub."""

    PUBSUB_CHANNEL = "shunya:ws:broadcast"

    def __init__(self, store: RedisBackend | None = None) -> None:
        self._lock = threading.Lock()
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._store = store
        self._pubsub_thread: Optional[threading.Thread] = None
        self._pubsub_stop = threading.Event()
        self.messages_broadcast = 0
        self.pubsub_messages_received = 0

    def register_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._lock:
            self._loop = loop
        self._ensure_pubsub_listener()

    def _ensure_pubsub_listener(self) -> None:
        store = self._store or redis_backend
        client = getattr(store, "_redis_client", None)
        if client is None or self._pubsub_thread is not None:
            return
        self._pubsub_stop.clear()

        def _listen() -> None:
            try:
                ps = client.pubsub(ignore_subscribe_messages=True)
                ps.subscribe(self.PUBSUB_CHANNEL)
                while not self._pubsub_stop.is_set():
                    msg = ps.get_message(timeout=0.5)
                    if not msg or msg.get("type") != "message":
                        continue
                    try:
                        data = json.loads(msg["data"])
                        channels = data.get("channels") or []
                        envelope = data.get("envelope") or {}
                        self.pubsub_messages_received += 1
                        self._deliver_local(channels, envelope)
                    except Exception as exc:
                        logger.debug("Invalid Redis pubsub WS frame: %s", exc)
                ps.close()
            except Exception as exc:
                logger.warning("Redis pubsub listener stopped: %s", exc)

        t = threading.Thread(target=_listen, name="shunya-ws-pubsub", daemon=True)
        self._pubsub_thread = t
        t.start()

    def stop_pubsub_listener(self) -> None:
        self._pubsub_stop.set()
        if self._pubsub_thread is not None and self._pubsub_thread.is_alive():
            self._pubsub_thread.join(timeout=1.5)
        self._pubsub_thread = None

    async def connect(self, channel: str, websocket: WebSocket, *, accept: bool = True) -> None:
        self.register_loop(asyncio.get_running_loop())
        if accept:
            await websocket.accept()
        with self._lock:
            self._channels[channel].add(websocket)

    def disconnect(self, channel: str, websocket: WebSocket) -> None:
        with self._lock:
            conns = self._channels.get(channel)
            if conns is not None:
                conns.discard(websocket)
                if not conns:
                    self._channels.pop(channel, None)

    async def _send_channel_async(self, channel: str, message: dict[str, Any]) -> None:
        with self._lock:
            targets = list(self._channels.get(channel, set()))
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        if dead:
            with self._lock:
                conns = self._channels.get(channel)
                if conns:
                    for ws in dead:
                        conns.discard(ws)

    def _deliver_local(self, channels: list[str] | tuple[str, ...], envelope: dict[str, Any]) -> None:
        with self._lock:
            loop = self._loop
            active_targets = [c for c in channels if self._channels.get(c)]
        if not active_targets or loop is None or loop.is_closed():
            return

        async def _dispatch() -> None:
            for ch in active_targets:
                await self._send_channel_async(ch, envelope)

        try:
            running = asyncio.get_running_loop()
            if running is loop:
                loop.create_task(_dispatch())
                return
        except RuntimeError:
            pass

        try:
            asyncio.run_coroutine_threadsafe(_dispatch(), loop)
        except Exception as exc:
            logger.debug("WebSocket broadcast skipped: %s", exc)

    def broadcast(self, channels: list[str] | tuple[str, ...], message: dict[str, Any]) -> None:
        """Broadcast JSON payload locally or via Redis Pub/Sub across all API instances."""
        envelope = {"timestamp": _utc_iso(), **message}
        with self._lock:
            self.messages_broadcast += 1
        store = self._store or redis_backend
        if getattr(store, "_redis_client", None) is not None:
            published = store.publish(
                self.PUBSUB_CHANNEL,
                json.dumps({"channels": list(channels), "envelope": envelope}, default=str),
            )
            if published > 0:
                return
        self._deliver_local(channels, envelope)

    def stats(self) -> dict[str, Any]:
        store = self._store or redis_backend
        with self._lock:
            return {
                "active_channels": len(self._channels),
                "active_connections": sum(len(v) for v in self._channels.values()),
                "messages_broadcast": self.messages_broadcast,
                "pubsub_mode": "redis_pubsub" if getattr(store, "_redis_client", None) is not None else "local_only",
                "pubsub_messages_received": self.pubsub_messages_received,
            }


# Shared singletons used across API routers
redis_backend = RedisBackend()
result_cache = OptimisationResultCache(redis_backend)
idempotency_guard = IdempotencyGuard(redis_backend)
job_manager = FaultTolerantJobManager()
ws_hub = SeatingWebSocketHub(redis_backend)
