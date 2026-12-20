"""Sliding-window rate limiting utilities backed by Redis (when configured) or thread-safe memory."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import HTTPException, Request

from backend.services.redis_runtime import redis_backend


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def get_client_ip(request: Request) -> str:
    """Resolve client IP while only trusting proxy headers when connecting from loopback Nginx."""
    peer_host = request.client.host if request.client and request.client.host else "unknown"
    if peer_host in {"127.0.0.1", "::1", "localhost"}:
        real_ip = (request.headers.get("x-real-ip") or "").strip()
        if real_ip:
            return real_ip
        xff = (request.headers.get("x-forwarded-for") or "").strip()
        if xff:
            return xff.split(",")[0].strip() or peer_host
    return peer_host


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter with optional Redis shared counters."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._windows: dict[str, deque[float]] = defaultdict(deque)

    def check(
        self,
        *,
        bucket: str,
        key: str,
        limit: int,
        window_seconds: int,
        detail: Optional[str] = None,
    ) -> None:
        if not _env_bool("SHUNYA_RATE_LIMIT_ENABLED", True):
            return
        if limit <= 0 or window_seconds <= 0:
            return

        now = time.monotonic()
        cutoff = now - float(window_seconds)
        full_key = f"shunya:rl:{bucket}:{key}"

        client = getattr(redis_backend, "_redis_client", None)
        if client is not None:
            try:
                now_ms = time.time()
                member = f"{now_ms:.6f}:{threading.get_ident()}"
                pipe = client.pipeline()
                pipe.zremrangebyscore(full_key, 0, now_ms - window_seconds)
                pipe.zcard(full_key)
                pipe.zadd(full_key, {member: now_ms})
                pipe.expire(full_key, window_seconds + 5)
                _, current_count, _, _ = pipe.execute()
                if int(current_count) >= limit:
                    client.zrem(full_key, member)
                    raise HTTPException(
                        status_code=429,
                        detail=detail or "Too many requests. Please wait before trying again.",
                        headers={"Retry-After": str(window_seconds)},
                    )
                return
            except HTTPException:
                raise
            except Exception as exc:
                if getattr(redis_backend, "strict_mode", False):
                    raise HTTPException(
                        status_code=503,
                        detail="Distributed rate limiter unavailable (REDIS_STRICT_MODE=true).",
                    ) from exc
                # Fall through cleanly to local in-memory limiter if Redis hiccups
                pass
        elif getattr(redis_backend, "strict_mode", False):
            raise HTTPException(
                status_code=503,
                detail="Distributed rate limiter unavailable (REDIS_STRICT_MODE=true).",
            )

        with self._lock:
            dq = self._windows[full_key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                oldest = dq[0]
                retry_after = max(1, int((oldest + window_seconds) - now) + 1)
                raise HTTPException(
                    status_code=429,
                    detail=detail or "Too many requests. Please wait before trying again.",
                    headers={"Retry-After": str(retry_after)},
                )
            dq.append(now)

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()
        client = getattr(redis_backend, "_redis_client", None)
        if client is not None:
            try:
                keys = list(client.scan_iter(match="shunya:rl:*"))
                if keys:
                    client.delete(*keys)
            except Exception:
                pass


rate_limiter = SlidingWindowRateLimiter()


def enforce_auth_login_rate_limit(
    request: Request,
    *,
    route_key: str,
    identifier: Optional[str] = None,
) -> None:
    ip = get_client_ip(request)
    window = _env_int("SHUNYA_RATE_LIMIT_AUTH_WINDOW_SECONDS", 60)
    ip_limit = _env_int("SHUNYA_RATE_LIMIT_AUTH_LOGIN_MAX", 40)
    acct_limit = _env_int("SHUNYA_RATE_LIMIT_AUTH_LOGIN_ACCT_MAX", 25)

    rate_limiter.check(
        bucket=f"auth_login:{route_key}",
        key=ip,
        limit=ip_limit,
        window_seconds=window,
        detail="Too many authentication attempts from this network. Please retry shortly.",
    )
    if identifier and identifier.strip():
        norm_id = identifier.strip().lower()
        rate_limiter.check(
            bucket=f"auth_login_acct:{route_key}",
            key=f"{ip}:{norm_id}",
            limit=acct_limit,
            window_seconds=window,
            detail="Too many sign-in attempts for this account. Please wait a minute and retry.",
        )


def enforce_auth_register_rate_limit(request: Request, *, route_key: str) -> None:
    ip = get_client_ip(request)
    window = _env_int("SHUNYA_RATE_LIMIT_AUTH_WINDOW_SECONDS", 60)
    limit = _env_int("SHUNYA_RATE_LIMIT_AUTH_REGISTER_MAX", 25)
    rate_limiter.check(
        bucket=f"auth_register:{route_key}",
        key=ip,
        limit=limit,
        window_seconds=window,
        detail="Too many registration/onboarding requests. Please retry shortly.",
    )


def enforce_password_reset_rate_limit(request: Request, *, route_key: str) -> None:
    ip = get_client_ip(request)
    window = _env_int("SHUNYA_RATE_LIMIT_RESET_WINDOW_SECONDS", 300)
    limit = _env_int("SHUNYA_RATE_LIMIT_PASSWORD_RESET_MAX", 12)
    rate_limiter.check(
        bucket=f"auth_reset:{route_key}",
        key=ip,
        limit=limit,
        window_seconds=window,
        detail="Too many password recovery attempts. Please wait a few minutes.",
    )


def enforce_public_solver_rate_limit(request: Request) -> None:
    ip = get_client_ip(request)
    window = _env_int("SHUNYA_RATE_LIMIT_SOLVER_WINDOW_SECONDS", 60)
    limit = _env_int("SHUNYA_RATE_LIMIT_PUBLIC_SOLVE_MAX", 20)
    rate_limiter.check(
        bucket="public_phase1_solve",
        key=ip,
        limit=limit,
        window_seconds=window,
        detail="Public Phase 1 demo solver rate limit exceeded. Sign in or retry shortly.",
    )


def enforce_authenticated_solver_rate_limit(request: Request, *, user_id: int) -> None:
    ip = get_client_ip(request)
    window = _env_int("SHUNYA_RATE_LIMIT_SOLVER_WINDOW_SECONDS", 60)
    limit = _env_int("SHUNYA_RATE_LIMIT_SOLVER_MAX", 40)
    rate_limiter.check(
        bucket="auth_solver",
        key=f"{user_id}:{ip}",
        limit=limit,
        window_seconds=window,
        detail="Optimisation rate limit reached. Please pause briefly before running more solves.",
    )
