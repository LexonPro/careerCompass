from collections import defaultdict, deque
from functools import wraps
import os
import re
import secrets
import threading
import time
from urllib.parse import urlparse

from flask import jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import database

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def get_or_create_secret_key(base_dir: str) -> str:
    """Loads Flask secret key from environment or creates an untracked local dev secret file."""
    env_key = os.environ.get("CAREER_COMPASS_SECRET_KEY")
    if env_key:
        return env_key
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
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if len(url) > 1000:
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def validate_registration(email: str, full_name: str, password: str):
    if not isinstance(email, str) or not EMAIL_REGEX.match(email.strip()):
        return "Please enter a valid email address."
    if not isinstance(full_name, str) or len(full_name.strip()) < 2 or len(full_name.strip()) > 100:
        return "Full name must be between 2 and 100 characters."
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must not exceed 128 characters."
    return None


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = database.get_user_by_id(user_id)
    if not user or not user.get("is_active", 1):
        session.pop("user_id", None)
        return None
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"status": "error", "message": "Authentication required. Please sign in."}), 401
        return fn(*args, **kwargs)
    return wrapper


class SlidingWindowRateLimiter:
    """Thread-safe in-memory rate limiter for auth, sync, and AI endpoints."""

    def __init__(self):
        self._buckets = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            q = self._buckets[key]
            cutoff = now - window_seconds
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(int(window_seconds - (now - q[0])), 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(bucket_name: str, limit: int = 30, window_seconds: int = 60):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            # Allow test suite to disable rate limit globally unless explicitly testing rate limiting
            if os.environ.get("CAREER_COMPASS_ENFORCE_RATE_LIMIT", "1") == "0":
                return fn(*args, **kwargs)
            client_ip = request.remote_addr or "local"
            key = f"{bucket_name}:{client_ip}"
            allowed, retry_after = rate_limiter.allow(key, limit, window_seconds)
            if not allowed:
                return jsonify({
                    "status": "error",
                    "message": f"Too many requests. Please wait {retry_after} seconds and try again.",
                    "retry_after": retry_after,
                }), 429
            return fn(*args, **kwargs)
        return wrapper
    return decorator
