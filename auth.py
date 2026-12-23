from collections import defaultdict, deque
from functools import wraps
import hmac
import ipaddress
import os
import re
import secrets
import socket
import threading
import time
from urllib.parse import urlparse

from flask import jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import database

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
USER_ROLES = ("user", "admin")
COMMON_WEAK_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789",
    "qwerty123", "admin123", "welcome1", "letmein123",
}
_DUMMY_PASSWORD_HASH = generate_password_hash("DummyTimingProtection9!", method="scrypt", salt_length=16)


def load_dotenv_if_present(base_dir: str):
    """Loads key=value pairs from .env into os.environ without overriding existing vars."""
    env_path = os.path.join(base_dir, ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                    val = val[1:-1]
                if key and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
                    os.environ.setdefault(key, val)
    except Exception:
        pass


def get_or_create_secret_key(base_dir: str) -> str:
    """
    Loads Flask secret key from CAREER_COMPASS_SECRET_KEY or an untracked 0600 file.
    Set CAREER_COMPASS_REQUIRE_ENV_SECRET=1 in production to require explicit env configuration.
    """
    env_key = os.environ.get("CAREER_COMPASS_SECRET_KEY", "").strip()
    if env_key:
        if len(env_key) < 32:
            raise RuntimeError("CAREER_COMPASS_SECRET_KEY must be at least 32 characters long.")
        return env_key

    if os.environ.get("CAREER_COMPASS_REQUIRE_ENV_SECRET", "0") == "1":
        raise RuntimeError("CAREER_COMPASS_SECRET_KEY must be configured when CAREER_COMPASS_REQUIRE_ENV_SECRET=1.")

    secret_file = os.path.join(base_dir, ".flask_secret")
    if os.path.exists(secret_file):
        try:
            with open(secret_file, "r", encoding="utf-8") as f:
                val = f.read().strip()
                if len(val) >= 32:
                    return val
        except Exception:
            pass
    generated = secrets.token_hex(32)
    try:
        with open(secret_file, "w", encoding="utf-8") as f:
            f.write(generated)
        os.chmod(secret_file, 0o600)
    except Exception:
        pass
    return generated


def is_safe_http_url(url: str) -> bool:
    """Validates user/feed URLs for safe http(s) links (prevents javascript:/data: XSS schemes)."""
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if len(url) > 1000 or any(ch in url for ch in ("\r", "\n", "\x00")):
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc) and parsed.username is None and parsed.password is None
    except Exception:
        return False


def is_safe_external_fetch_url(url: str) -> bool:
    """
    Validates external server-side fetch URLs against SSRF:
    requires http/https, no embedded credentials, non-local hostname, and non-private resolved IPs.
    """
    if not is_safe_http_url(url):
        return False
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").strip().lower()
        if not host or host in ("localhost", "ip6-localhost") or host.endswith(".local") or host.endswith(".internal"):
            return False

        # Direct IP literal check first
        try:
            ip_obj = ipaddress.ip_address(host)
            return not (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            )
        except ValueError:
            pass

        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        if not infos:
            return False
        for info in infos:
            addr_str = info[4][0].split("%")[0]
            ip_obj = ipaddress.ip_address(addr_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False
        return True
    except Exception:
        return False


def validate_registration(email: str, full_name: str, password: str):
    if not isinstance(email, str) or not EMAIL_REGEX.match(email.strip()) or len(email.strip()) > 254:
        return "Please enter a valid email address."
    if not isinstance(full_name, str) or len(full_name.strip()) < 2 or len(full_name.strip()) > 100:
        return "Full name must be between 2 and 100 characters."
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must not exceed 128 characters."
    if not (any(c.islower() for c in password) and any(c.isupper() for c in password) and any(c.isdigit() for c in password)):
        return "Password must include uppercase, lowercase, and numeric characters."
    if password.strip().lower() in COMMON_WEAK_PASSWORDS:
        return "Please choose a less predictable password."
    local_part = email.strip().lower().split("@")[0]
    if len(local_part) >= 4 and local_part in password.lower():
        return "Password must not contain your email username."
    return None


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="scrypt", salt_length=16)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or not password:
        check_password_hash(_DUMMY_PASSWORD_HASH, password or "invalid")
        return False
    return check_password_hash(password_hash, password)


def verify_password_constant_time(user_row: dict | None, password: str) -> bool:
    """Runs scrypt verification even when the user account is missing to reduce timing leaks."""
    if not user_row:
        check_password_hash(_DUMMY_PASSWORD_HASH, password or "invalid")
        return False
    return verify_password(user_row.get("password_hash") or "", password)


def get_or_create_csrf_token() -> str:
    token = session.get("csrf_token")
    if not token or not isinstance(token, str) or len(token) < 32:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def validate_csrf_token(candidate: str | None) -> bool:
    expected = session.get("csrf_token")
    if not expected or not candidate or not isinstance(candidate, str):
        return False
    return hmac.compare_digest(expected, candidate.strip())


def get_admin_email_allowlist() -> set[str]:
    raw = os.environ.get("CAREER_COMPASS_ADMIN_EMAILS", "").strip()
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = database.get_user_by_id(user_id)
    if not user or not user.get("is_active", 1):
        session.pop("user_id", None)
        return None
    # Allow explicit operator-configured admin emails without trusting user-submitted roles
    if user.get("email", "").lower() in get_admin_email_allowlist() and user.get("role") != "admin":
        database.set_user_role(user["id"], "admin")
        user["role"] = "admin"
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"status": "error", "message": "Authentication required. Please sign in."}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"status": "error", "message": "Authentication required. Please sign in."}), 401
        if user.get("role") != "admin":
            database.log_audit_event(
                user["id"], "unauthorized_admin_access", "route", request.path, request.remote_addr
            )
            return jsonify({"status": "error", "message": "Administrator privileges required."}), 403
        return fn(*args, **kwargs)
    return wrapper


class SlidingWindowRateLimiter:
    """Thread-safe memory-bounded sliding-window rate limiter."""

    MAX_BUCKETS = 10000

    def __init__(self):
        self._buckets = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int, int]:
        now = time.monotonic()
        with self._lock:
            if len(self._buckets) >= self.MAX_BUCKETS and key not in self._buckets:
                stale_keys = [
                    k for k, q in self._buckets.items()
                    if not q or q[-1] < now - window_seconds
                ]
                for k in stale_keys:
                    del self._buckets[k]
                while len(self._buckets) >= self.MAX_BUCKETS:
                    oldest_key = next(iter(self._buckets))
                    del self._buckets[oldest_key]

            q = self._buckets[key]
            cutoff = now - window_seconds
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(int(window_seconds - (now - q[0])), 1)
                return False, retry_after, 0
            q.append(now)
            remaining = max(limit - len(q), 0)
            return True, 0, remaining

    def reset(self):
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


class OperationalMetrics:
    """Thread-safe, PII-free in-memory telemetry for production health & monitoring."""

    def __init__(self):
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._latencies_ms = deque(maxlen=250)
        self._counts = defaultdict(int)

    def record_http(self, status_code: int, latency_ms: float):
        with self._lock:
            self._counts["requests_total"] += 1
            if 400 <= status_code < 500:
                self._counts["http_4xx"] += 1
                if status_code == 429:
                    self._counts["rate_limit_429"] += 1
            elif status_code >= 500:
                self._counts["http_5xx"] += 1
            self._latencies_ms.append(round(float(latency_ms), 2))

    def record_event(self, metric_name: str, count: int = 1):
        with self._lock:
            self._counts[metric_name] += count

    def snapshot(self) -> dict:
        with self._lock:
            lats = sorted(self._latencies_ms)
            n = len(lats)
            avg_ms = round(sum(lats) / n, 2) if n else 0.0
            p95_ms = lats[min(int(0.95 * n), n - 1)] if n else 0.0
            return {
                "uptime_seconds": int(time.time() - self._started_at),
                "requests_total": self._counts["requests_total"],
                "http_4xx": self._counts["http_4xx"],
                "http_5xx": self._counts["http_5xx"],
                "rate_limit_429": self._counts["rate_limit_429"],
                "resume_analyses_total": self._counts["resume_analyses_total"],
                "resume_parse_failures": self._counts["resume_parse_failures"],
                "resume_scanned_rejections": self._counts["resume_scanned_rejections"],
                "sync_runs_total": self._counts["sync_runs_total"],
                "sync_source_failures": self._counts["sync_source_failures"],
                "latency_avg_ms": avg_ms,
                "latency_p95_ms": p95_ms,
            }

    def reset(self):
        with self._lock:
            self._latencies_ms.clear()
            self._counts.clear()


metrics = OperationalMetrics()


def validate_runtime_config(strict: bool = False) -> dict:
    """Evaluates security and deployment environment flags cleanly without exposing secret values."""
    prod_mode = os.environ.get("CAREER_COMPASS_PRODUCTION", "0") == "1"
    debug_on = os.environ.get("FLASK_DEBUG", "0") == "1"
    env_secret = os.environ.get("CAREER_COMPASS_SECRET_KEY", "").strip()
    require_env_secret = os.environ.get("CAREER_COMPASS_REQUIRE_ENV_SECRET", "0") == "1"
    secure_cookies = os.environ.get("CAREER_COMPASS_SECURE_COOKIES", "0") == "1"
    trust_proxy = os.environ.get("CAREER_COMPASS_TRUST_PROXY", "0") == "1"

    warnings = []
    errors = []

    if debug_on:
        msg = "FLASK_DEBUG=1 must not be enabled in production."
        (errors if prod_mode else warnings).append(msg)
    if len(env_secret) < 32:
        msg = "CAREER_COMPASS_SECRET_KEY is not configured via env (falling back to local .flask_secret)."
        (errors if (prod_mode or require_env_secret) else warnings).append(msg)
    if not secure_cookies:
        warnings.append("CAREER_COMPASS_SECURE_COOKIES=0 (enable =1 when serving over HTTPS).")

    if strict and errors:
        raise RuntimeError("; ".join(errors))

    return {
        "production_mode": prod_mode,
        "debug_enabled": debug_on,
        "env_secret_configured": len(env_secret) >= 32,
        "secure_cookies": secure_cookies,
        "trust_proxy": trust_proxy,
        "scheduler_enabled": os.environ.get("CAREER_COMPASS_DISABLE_SCHEDULER", "0") != "1",
        "warnings": warnings,
        "errors": errors,
    }


def rate_limit(bucket_name: str, limit: int = 30, window_seconds: int = 60):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if os.environ.get("CAREER_COMPASS_ENFORCE_RATE_LIMIT", "1") == "0":
                return fn(*args, **kwargs)
            client_ip = request.remote_addr or "local"
            key = f"{bucket_name}:{client_ip}"
            allowed, retry_after, remaining = rate_limiter.allow(key, limit, window_seconds)
            if not allowed:
                metrics.record_event("rate_limit_blocked")
                resp = jsonify({
                    "status": "error",
                    "message": f"Too many requests. Please wait {retry_after} seconds and try again.",
                    "retry_after": retry_after,
                })
                resp.status_code = 429
                resp.headers["Retry-After"] = str(retry_after)
                resp.headers["X-RateLimit-Limit"] = str(limit)
                resp.headers["X-RateLimit-Remaining"] = "0"
                return resp
            result = fn(*args, **kwargs)
            from flask import make_response
            resp = make_response(result)
            resp.headers.setdefault("X-RateLimit-Limit", str(limit))
            resp.headers.setdefault("X-RateLimit-Remaining", str(remaining))
            return resp
        return wrapper
    return decorator
