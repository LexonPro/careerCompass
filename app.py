import csv
from datetime import datetime, timedelta
import io
import os
import re
import sqlite3
import time
from urllib.parse import urlparse

from flask import Flask, g, jsonify, render_template, request, Response, session

import ai_chatbot
import ats_engine
import auth
import database
import opportunity_aggregator
import parser_engine
import recommender
import sync_service

_BASE_DIR = os.path.dirname(__file__)
auth.load_dotenv_if_present(_BASE_DIR)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = auth.get_or_create_secret_key(_BASE_DIR)
if os.environ.get("CAREER_COMPASS_TRUST_PROXY", "0") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload limit
app.config["SESSION_COOKIE_NAME"] = "cc_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)
if os.environ.get("CAREER_COMPASS_SECURE_COOKIES", "0") == "1":
    app.config["SESSION_COOKIE_SECURE"] = True

_runtime_cfg = auth.validate_runtime_config(strict=os.environ.get("CAREER_COMPASS_PRODUCTION", "0") == "1")
for _cfg_warn in _runtime_cfg.get("warnings", []):
    app.logger.warning("Runtime config warning: %s", _cfg_warn)

# Ensure SQLite DB & migrations are initialized on startup
database.init_db()


def _get_allowed_origins() -> set[str]:
    raw = os.environ.get("CAREER_COMPASS_ALLOWED_ORIGINS", "").strip()
    origins = set()
    for part in raw.split(","):
        o = part.strip().rstrip("/")
        if o and o != "*":
            origins.add(o)
    return origins


def _get_current_guest_session_token():
    tok = session.get("guest_token")
    if isinstance(tok, str) and len(tok.strip()) >= 16:
        return tok.strip()
    return None


def _get_or_create_guest_session_token() -> str:
    tok = _get_current_guest_session_token()
    if not tok:
        import secrets
        tok = secrets.token_urlsafe(32)
        session["guest_token"] = tok
    session.permanent = True
    return tok


@app.before_request
def protect_origin_and_csrf():
    g._req_t0 = time.perf_counter()
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None

    # Validate Origin / Referer on state-changing requests to block cross-site writes
    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    allowed = _get_allowed_origins()
    self_origin = request.host_url.rstrip("/")
    if origin:
        if origin != self_origin and origin not in allowed:
            database.log_audit_event(None, "blocked_cross_origin", "route", request.path, request.remote_addr)
            return jsonify({"status": "error", "message": "Untrusted request origin."}), 403
    else:
        referer = (request.headers.get("Referer") or "").strip()
        if referer:
            parsed_ref = urlparse(referer)
            ref_origin = (
                f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/")
                if parsed_ref.scheme and parsed_ref.netloc
                else ""
            )
            if ref_origin and ref_origin != self_origin and ref_origin not in allowed:
                database.log_audit_event(None, "blocked_cross_referer", "route", request.path, request.remote_addr)
                return jsonify({"status": "error", "message": "Untrusted request referer."}), 403

    csrf_enforced = app.config.get("CSRF_ENABLED", not app.testing)
    if csrf_enforced and (session.get("user_id") or session.get("csrf_token")):
        token = request.headers.get("X-CSRF-Token")
        if not auth.validate_csrf_token(token):
            database.log_audit_event(session.get("user_id"), "csrf_validation_failed", "route", request.path, request.remote_addr)
            return jsonify({"status": "error", "message": "Missing or invalid CSRF token. Reload and try again."}), 403
    return None


@app.after_request
def apply_security_and_cors_headers(response):
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' https: data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'self'; "
        "form-action 'self'",
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    if os.environ.get("CAREER_COMPASS_SECURE_COOKIES", "0") == "1" or request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    t0 = getattr(g, "_req_t0", None)
    latency_ms = ((time.perf_counter() - t0) * 1000.0) if t0 is not None else 0.0
    auth.metrics.record_http(response.status_code, latency_ms)

    sensitive_prefixes = (
        "/api/auth", "/api/profile", "/api/applications", "/api/history",
        "/api/admin", "/api/opportunities/sync", "/api/analyze",
        "/api/opportunities/recommended", "/api/health", "/health",
    )
    if request.path.startswith(sensitive_prefixes):
        response.headers["Cache-Control"] = "no-store, private"

    allowed_origins = _get_allowed_origins()
    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    if allowed_origins and origin and origin in allowed_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-CSRF-Token"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response.headers["Vary"] = "Origin"
    return response


@app.errorhandler(404)
def handle_not_found(err):
    if request.path.startswith("/api/"):
        return jsonify({"status": "error", "message": "Endpoint not found."}), 404
    return err


@app.errorhandler(405)
def handle_method_not_allowed(err):
    if request.path.startswith("/api/"):
        return jsonify({"status": "error", "message": "HTTP method not allowed."}), 405
    return err


@app.errorhandler(413)
def handle_file_too_large(_err):
    return jsonify({"status": "error", "message": "Uploaded file exceeds the 10MB size limit."}), 413


@app.errorhandler(500)
def handle_server_error(_err):
    if request.path.startswith("/api/"):
        return jsonify({"status": "error", "message": "Internal server error."}), 500
    return "Internal server error.", 500


@app.errorhandler(sqlite3.Error)
def handle_database_error(err):
    auth.metrics.record_event("db_errors_total")
    app.logger.error("Database failure (%s) on %s", type(err).__name__, request.path)
    if request.path.startswith("/api/"):
        return jsonify({"status": "error", "message": "Service temporarily unavailable due to a database error."}), 503
    return "Service temporarily unavailable.", 503


@app.route("/")
def index():
    csrf_token = auth.get_or_create_csrf_token()
    return render_template("index.html", csrf_token=csrf_token)


@app.route("/api/auth/csrf", methods=["GET"])
def get_csrf_token_route():
    return jsonify({"status": "success", "csrf_token": auth.get_or_create_csrf_token()}), 200


# ==========================================
# AUTHENTICATION & USER PROFILE ROUTES
# ==========================================

@app.route("/api/auth/register", methods=["POST"])
@auth.rate_limit("auth_register", limit=15, window_seconds=60)
def register():
    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    data = data or {}

    email = (data.get("email") or "").strip().lower()
    full_name = (data.get("full_name") or "").strip()
    password = data.get("password") or ""

    err = auth.validate_registration(email, full_name, password)
    if err:
        return jsonify({"status": "error", "message": err}), 400

    if database.get_user_by_email(email):
        return jsonify({"status": "error", "message": "An account with this email already exists."}), 409

    # Never honor client-supplied role fields; only operator env allowlist can grant admin
    role = "admin" if email in auth.get_admin_email_allowlist() else "user"
    guest_tok = _get_current_guest_session_token()
    user_id = database.create_user(email, full_name, auth.hash_password(password), role=role)
    if guest_tok:
        database.claim_guest_scans(guest_tok, user_id)

    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    csrf_token = auth.get_or_create_csrf_token()
    database.log_audit_event(user_id, "user_registered", "user", user_id, request.remote_addr)

    user = database.get_user_by_id(user_id)
    profile = database.get_user_profile(user_id)
    return jsonify({"status": "success", "user": user, "profile": profile, "csrf_token": csrf_token}), 201


@app.route("/api/auth/login", methods=["POST"])
@auth.rate_limit("auth_login", limit=20, window_seconds=60)
def login():
    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    data = data or {}

    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"status": "error", "message": "Email and password are required."}), 400

    user_row = database.get_user_by_email(email)
    if not auth.verify_password_constant_time(user_row, password):
        database.log_audit_event(None, "login_failed", "user", email[:100], request.remote_addr)
        return jsonify({"status": "error", "message": "Invalid email or password."}), 401

    if not user_row.get("is_active", 1):
        return jsonify({"status": "error", "message": "This account is inactive."}), 403

    guest_tok = _get_current_guest_session_token()
    if guest_tok:
        database.claim_guest_scans(guest_tok, user_row["id"])

    session.clear()
    session.permanent = True
    session["user_id"] = user_row["id"]
    csrf_token = auth.get_or_create_csrf_token()
    database.log_audit_event(user_row["id"], "login_success", "user", user_row["id"], request.remote_addr)

    user = auth.get_current_user()
    profile = database.get_user_profile(user_row["id"])
    return jsonify({"status": "success", "user": user, "profile": profile, "csrf_token": csrf_token}), 200


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    user = auth.get_current_user()
    if user:
        database.log_audit_event(user["id"], "logout", "user", user["id"], request.remote_addr)
    session.clear()
    csrf_token = auth.get_or_create_csrf_token()
    return jsonify({"status": "success", "message": "Logged out successfully.", "csrf_token": csrf_token}), 200


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    csrf_token = auth.get_or_create_csrf_token()
    user = auth.get_current_user()
    if not user:
        return jsonify({"status": "success", "authenticated": False, "user": None, "profile": None, "csrf_token": csrf_token}), 200
    profile = database.get_user_profile(user["id"])
    return jsonify({"status": "success", "authenticated": True, "user": user, "profile": profile, "csrf_token": csrf_token}), 200


@app.route("/api/profile", methods=["GET"])
@auth.login_required
def get_profile():
    user = auth.get_current_user()
    profile = database.get_user_profile(user["id"])
    return jsonify({"status": "success", "user": user, "profile": profile}), 200


@app.route("/api/profile", methods=["PUT", "PATCH"])
@auth.login_required
@auth.rate_limit("profile_update", limit=30, window_seconds=60)
def update_profile_route():
    user = auth.get_current_user()
    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Request body must be a JSON object."}), 400

    cleaned = {}
    for list_field in (
        "preferred_domains",
        "preferred_roles",
        "preferred_locations",
        "preferred_work_modes",
        "preferred_employment_types",
        "resume_skills",
    ):
        if list_field in data:
            val = data[list_field]
            if not isinstance(val, list):
                return jsonify({"status": "error", "message": f"{list_field} must be a list."}), 400
            cleaned[list_field] = [str(x).strip() for x in val if str(x).strip()]

    if "graduation_year" in data:
        gy = data["graduation_year"]
        if gy in (None, ""):
            cleaned["graduation_year"] = None
        else:
            try:
                gy_int = int(gy)
                if gy_int < 1990 or gy_int > 2040:
                    return jsonify({"status": "error", "message": "Graduation year must be between 1990 and 2040."}), 400
                cleaned["graduation_year"] = gy_int
            except (TypeError, ValueError):
                return jsonify({"status": "error", "message": "Invalid graduation year."}), 400

    if "experience_years" in data:
        ey = data["experience_years"]
        if ey in (None, ""):
            cleaned["experience_years"] = 0.0
        else:
            try:
                ey_float = float(ey)
                if ey_float < 0 or ey_float > 60:
                    return jsonify({"status": "error", "message": "Experience years must be between 0 and 60."}), 400
                cleaned["experience_years"] = ey_float
            except (TypeError, ValueError):
                return jsonify({"status": "error", "message": "Invalid experience years."}), 400

    if "experience_level" in data:
        el = str(data["experience_level"] or "").strip()
        allowed_exp = {"Fresher", "0-1 years", "1-2 years", "2-3 years", "3+ years"}
        if el and el not in allowed_exp:
            return jsonify({"status": "error", "message": f"Invalid experience level. Allowed: {', '.join(sorted(allowed_exp))}"}), 400
        cleaned["experience_level"] = el or "Fresher"

    if "full_name" in data:
        fn = str(data["full_name"] or "").strip()
        if len(fn) < 2 or len(fn) > 100:
            return jsonify({"status": "error", "message": "Full name must be between 2 and 100 characters."}), 400
        cleaned["full_name"] = fn

    profile = database.update_user_profile(user["id"], cleaned)
    updated_user = database.get_user_by_id(user["id"])
    return jsonify({"status": "success", "user": updated_user, "profile": profile}), 200


# ==========================================
# EXISTING RESUME ANALYZER & CHATBOT ROUTES
# ==========================================

@app.route("/api/roles", methods=["GET"])
def get_roles():
    roles = database.get_all_roles()
    return jsonify({"status": "success", "roles": roles})


@app.route("/api/analyze", methods=["POST"])
@auth.rate_limit("analyze_resume", limit=20, window_seconds=60)
def analyze_resume():
    try:
        user_name = re.sub(r"[\x00-\x1f\x7f]", "", request.form.get("user_name", "Student User")).strip()[:100] or "Student User"
        target_role = re.sub(r"[\x00-\x1f\x7f]", "", request.form.get("target_role", "Data Engineer")).strip()[:100] or "Data Engineer"
        custom_jd = request.form.get("custom_jd", "").strip()[:25000]
        raw_text_input = request.form.get("resume_text", "").strip()[:100000]

        resume_text = ""
        filename = "pasted_resume.txt"
        extraction_info = None

        if "resume_file" in request.files and request.files["resume_file"].filename != "":
            file = request.files["resume_file"]
            raw_fname = os.path.basename(file.filename or "uploaded_resume")
            filename = re.sub(r"[^A-Za-z0-9._\- ]", "_", raw_fname).strip()[:120] or "uploaded_resume"
            try:
                extraction_info = parser_engine.inspect_and_extract_file(file)
                resume_text = extraction_info["text"]
            except ValueError as ve:
                auth.metrics.record_event("resume_parse_failures")
                msg_lower = str(ve).lower()
                if "scanned" in msg_lower or "ocr" in msg_lower:
                    auth.metrics.record_event("resume_scanned_rejections")
                return jsonify({"status": "error", "message": str(ve)}), 400
        elif raw_text_input:
            resume_text = raw_text_input
        else:
            return jsonify({"status": "error", "message": "Please upload a resume file (PDF/DOCX/TXT) or paste resume text."}), 400

        if not resume_text or len(resume_text.strip()) < 30:
            return jsonify({"status": "error", "message": "Could not extract sufficient text from the resume (minimum 30 characters)."}), 400

        # 1. Parse Resume safely (in-memory only, zero disk storage or PII logging)
        parsed_resume = parser_engine.parse_resume_text(resume_text, extraction_info=extraction_info)
        if user_name != "Student User":
            parsed_resume["candidate_name"] = user_name

        # 2. Fetch Role Taxonomy
        taxonomy = database.get_role_taxonomy(target_role)
        if not taxonomy:
            jd_skills = parser_engine.extract_skills(custom_jd) if custom_jd else []
            core_skills = jd_skills[:10] if jd_skills else ["python", "sql", "git", "rest api", "html5", "javascript"]
            taxonomy = {
                "role_name": target_role,
                "description": custom_jd or "Custom Target Role",
                "core_skills": core_skills,
                "optional_skills": ["docker", "aws", "postgresql"],
                "recommended_projects": ["Full-Stack Web Application", "RESTful API Integration"],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Foundations & Syntax", "details": "Master core programming concepts and SQL database queries."},
                    {"week": "Weeks 3-4", "title": "Frameworks & Architecture", "details": "Learn key frameworks and API development."},
                    {"week": "Weeks 5-6", "title": "Project Build & Deployment", "details": "Build and deploy a full-stack project to GitHub."}
                ]
            }

        # 3. Evaluate ATS & ML Predictions
        evaluation = ats_engine.evaluate_resume_ats(parsed_resume, taxonomy, custom_jd)

        response_data = {
            "status": "success",
            "candidate": {
                "name": parsed_resume["candidate_name"],
                "email": parsed_resume["email"],
                "phone": parsed_resume["phone"],
                "linkedin": parsed_resume["linkedin"],
                "github": parsed_resume["github"],
                "word_count": parsed_resume["word_count"],
                "bullet_count": parsed_resume["bullet_count"],
                "skills": parsed_resume["skills"],
                "skill_categories": parsed_resume["skill_categories"],
                "education": parsed_resume["education"],
                "degree": parsed_resume["degree"],
                "college": parsed_resume["college"],
                "graduation_year": parsed_resume["graduation_year"],
                "projects": parsed_resume["projects"],
                "internship_experience": parsed_resume["internship_experience"],
                "work_experience": parsed_resume["work_experience"],
                "certifications": parsed_resume["certifications"],
                "sections_detected": parsed_resume["sections_detected"],
                "missing_sections": parsed_resume["missing_sections"],
                "extraction_provenance": parsed_resume["extraction_provenance"],
                "extraction_diagnostics": parsed_resume["extraction_diagnostics"],
                "filename": filename
            },
            "target_role": target_role,
            "role_description": taxonomy["description"],
            "ats_score": evaluation["ats_score"],
            "readiness_score": evaluation["readiness_score"],
            "job_compatibility_score": evaluation["job_compatibility_score"],
            "resume_quality_score": evaluation["resume_quality_score"],
            "ml_prediction": evaluation.get("ml_prediction", {}),
            "scorecard": evaluation["scorecard"],
            "score_breakdown": evaluation["score_breakdown"],
            "score_methodology": evaluation["score_methodology"],
            "skill_gap": evaluation["skill_gap"],
            "custom_jd_analysis": evaluation.get("custom_jd_analysis", {"has_custom_jd": False, "matched_skills": [], "missing_skills": []}),
            "enhancements": evaluation["enhancements"],
            "boost_keywords": evaluation["boost_keywords"],
            "learning_roadmap": evaluation["learning_roadmap"],
            "recommended_projects": evaluation["recommended_projects"]
        }

        current_user = auth.get_current_user()
        uid = current_user["id"] if current_user else None
        guest_tok = None if uid else _get_or_create_guest_session_token()

        # Sync parsed skills into authenticated user's recommendation profile
        if uid:
            database.sync_resume_skills_to_profile(uid, parsed_resume["skills"], target_role)

        # 4. Save to Database (scoped by user_id or session guest_token)
        scan_id = database.save_scan(
            user_name=parsed_resume["candidate_name"],
            target_role=target_role,
            ats_score=evaluation["ats_score"],
            readiness_score=evaluation["readiness_score"],
            details={
                "candidate_name": parsed_resume["candidate_name"],
                "word_count": parsed_resume["word_count"],
                "skills_count": len(parsed_resume["skills"]),
                "skills": parsed_resume["skills"],
                "filename": filename,
                "ml_prediction": evaluation.get("ml_prediction", {}),
                "analysis_result": response_data,
            },
            user_id=uid,
            session_token=guest_tok,
        )
        response_data["scan_id"] = scan_id
        auth.metrics.record_event("resume_analyses_total")

        return jsonify(response_data)

    except Exception as e:
        auth.metrics.record_event("resume_parse_failures")
        app.logger.error("Error analyzing resume (%s)", type(e).__name__)
        return jsonify({"status": "error", "message": "Unable to process resume at this time."}), 500


@app.route("/api/chat", methods=["POST"])
@auth.rate_limit("ai_chat", limit=40, window_seconds=60)
def chat():
    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    data = data or {}

    raw_query = data.get("query", "")
    if not isinstance(raw_query, str) or not raw_query.strip():
        return jsonify({"status": "error", "message": "Query cannot be empty."}), 400

    user_query = raw_query.strip()[:1000]
    target_role = data.get("target_role", "Data Engineer")
    if not isinstance(target_role, str) or not target_role.strip():
        target_role = "Data Engineer"
    target_role = target_role.strip()[:100]
    ats_score = data.get("ats_score", None)
    missing_skills = data.get("missing_skills", [])
    if not isinstance(missing_skills, list):
        missing_skills = []
    opportunity = data.get("opportunity", None)
    if not isinstance(opportunity, dict):
        opportunity = None

    reply = ai_chatbot.ask_ai_career_assistant(
        user_query, target_role, ats_score, missing_skills, opportunity=opportunity
    )
    return jsonify({"status": "success", "reply": reply})


@app.route("/api/history", methods=["GET"])
@auth.rate_limit("history_read", limit=60, window_seconds=60)
def history():
    user = auth.get_current_user()
    guest_tok = None if user else _get_current_guest_session_token()
    scans = database.get_recent_scans(
        limit=15,
        user_id=user["id"] if user else None,
        session_token=guest_tok,
    )
    return jsonify({"status": "success", "scans": scans})


@app.route("/api/history/<int:scan_id>", methods=["GET"])
@auth.rate_limit("history_read", limit=60, window_seconds=60)
def get_history_item(scan_id):
    user = auth.get_current_user()
    guest_tok = None if user else _get_current_guest_session_token()
    scan = database.get_scan_by_id(
        scan_id,
        user_id=user["id"] if user else None,
        session_token=guest_tok,
    )
    if not scan:
        return jsonify({"status": "error", "message": "Scan not found"}), 404
    details = scan.get("details") or {}
    report = details.get("analysis_result")
    return jsonify({
        "status": "success",
        "scan": {
            "id": scan["id"],
            "user_name": scan["user_name"],
            "target_role": scan["target_role"],
            "ats_score": scan["ats_score"],
            "readiness_score": scan["readiness_score"],
            "timestamp": scan["timestamp"],
            "has_full_report": isinstance(report, dict),
            "report": report,
        }
    }), 200


@app.route("/api/history/<int:scan_id>", methods=["DELETE"])
@auth.rate_limit("history_delete", limit=30, window_seconds=60)
def delete_history_item(scan_id):
    user = auth.get_current_user()
    guest_tok = None if user else _get_current_guest_session_token()
    deleted = database.delete_scan(
        scan_id,
        user_id=user["id"] if user else None,
        session_token=guest_tok,
    )
    if not deleted:
        return jsonify({"status": "error", "message": "Scan not found"}), 404
    return jsonify({"status": "success", "message": "Scan deleted successfully"}), 200


# ==========================================
# OPPORTUNITY DISCOVERY & SYNC API ROUTES (STAGE 10)
# ==========================================

VALID_STIPEND_BRACKETS = {
    "unpaid", "below_10000", "10000_20000", "20000_40000", "40000_60000", "above_60000", "not_disclosed"
}
VALID_EXPERIENCE_LEVELS = {"Fresher", "0-1 years", "1-2 years", "2-3 years", "3+ years", "Not specified"}
VALID_POSTED_WINDOWS = {"24h", "3d", "7d", "15d", "30d", "any"}
VALID_DEADLINE_WINDOWS = {"today", "3d", "7d", "15d", "none"}
VALID_SORTS = {"latest", "oldest", "deadline", "highest_stipend", "relevant"}


def _extract_multi_param(args, name: str) -> list[str]:
    values = []
    for raw in args.getlist(name):
        for part in str(raw).split(","):
            cleaned = part.strip()
            if cleaned and cleaned.lower() != "all":
                values.append(cleaned)
    return list(dict.fromkeys(values))


def _parse_opportunity_filters(args):
    filters = {}

    raw_search = (args.get("search") or "").strip()[:120]
    filters["search"] = " ".join(raw_search.split()[:8])

    emp_types = _extract_multi_param(args, "employment_type")
    for et in emp_types:
        if et not in database.EMPLOYMENT_TYPES:
            return None, f"Invalid employment_type '{et}'."
    filters["employment_type"] = emp_types

    work_modes = _extract_multi_param(args, "work_mode")
    for wm in work_modes:
        if wm not in database.WORK_MODES:
            return None, f"Invalid work_mode '{wm}'."
    filters["work_mode"] = work_modes

    domains = _extract_multi_param(args, "domain")
    for dom in domains:
        if dom not in opportunity_aggregator.VALID_DOMAINS:
            return None, f"Invalid domain '{dom}'."
    filters["domain"] = domains

    filters["location"] = [loc[:60] for loc in _extract_multi_param(args, "location")[:15]]

    experiences = _extract_multi_param(args, "experience")
    for ex in experiences:
        if ex not in VALID_EXPERIENCE_LEVELS:
            return None, f"Invalid experience filter '{ex}'."
    filters["experience"] = experiences

    filters["source"] = _extract_multi_param(args, "source")

    brackets = _extract_multi_param(args, "stipend_bracket")
    for br in brackets:
        if br.lower() not in VALID_STIPEND_BRACKETS:
            return None, f"Invalid stipend_bracket '{br}'."
    filters["stipend_bracket"] = brackets

    for num_field in ("stipend_min", "stipend_max"):
        raw_num = (args.get(num_field) or "").strip()
        if raw_num:
            try:
                val = int(raw_num)
                if val < 0:
                    return None, f"{num_field} must be non-negative."
                filters[num_field] = val
            except ValueError:
                return None, f"{num_field} must be an integer."

    posted_after = (args.get("posted_after") or "").strip()
    if posted_after:
        if posted_after.lower() not in VALID_POSTED_WINDOWS and not re.match(r"^\d{4}-\d{2}-\d{2}$", posted_after):
            return None, "Invalid posted_after parameter."
        filters["posted_after"] = posted_after

    deadline_before = (args.get("deadline_before") or "").strip()
    if deadline_before:
        if deadline_before.lower() not in VALID_DEADLINE_WINDOWS and not re.match(r"^\d{4}-\d{2}-\d{2}$", deadline_before):
            return None, "Invalid deadline_before parameter."
        filters["deadline_before"] = deadline_before

    sort = (args.get("sort") or "latest").strip().lower()
    if sort not in VALID_SORTS:
        return None, f"Invalid sort parameter '{sort}'."
    filters["sort"] = sort

    raw_page = (args.get("page") or "1").strip()
    raw_page_size = (args.get("page_size") or "20").strip()
    try:
        page = int(raw_page)
        page_size = int(raw_page_size)
    except ValueError:
        return None, "page and page_size must be integers."
    if page < 1 or page_size < 1 or page_size > 100:
        return None, "page must be >= 1 and page_size must be between 1 and 100."
    filters["page"] = page
    filters["page_size"] = page_size
    filters["include_inactive"] = args.get("include_inactive", "0") == "1"

    return filters, None


@app.route("/api/opportunities", methods=["GET"])
@auth.rate_limit("opp_read", limit=120, window_seconds=60)
def list_opportunities_route():
    filters, err = _parse_opportunity_filters(request.args)
    if err:
        return jsonify({"status": "error", "message": err}), 400
    result = database.query_opportunities(filters)
    return jsonify({"status": "success", **result}), 200


@app.route("/api/opportunities/search", methods=["GET"])
@auth.rate_limit("opp_read", limit=120, window_seconds=60)
def search_opportunities_route():
    return list_opportunities_route()


@app.route("/api/opportunities/latest", methods=["GET"])
@auth.rate_limit("opp_read", limit=120, window_seconds=60)
def latest_opportunities_route():
    args = request.args.to_dict(flat=False)
    args["sort"] = ["latest"]
    from werkzeug.datastructures import MultiDict
    filters, err = _parse_opportunity_filters(MultiDict(args))
    if err:
        return jsonify({"status": "error", "message": err}), 400
    result = database.query_opportunities(filters)
    return jsonify({"status": "success", **result}), 200


@app.route("/api/opportunities/sources", methods=["GET"])
@auth.rate_limit("opp_read", limit=120, window_seconds=60)
def opportunity_sources_route():
    user = auth.get_current_user()
    is_admin = bool(user and user.get("role") == "admin")
    sources = database.get_opportunity_sources(include_sensitive=is_admin)
    active_total = sum(s.get("active_count", 0) for s in sources)
    return jsonify({"status": "success", "active_opportunities": active_total, "sources": sources}), 200


@app.route("/api/opportunities/recommended", methods=["GET"])
@auth.rate_limit("opp_read", limit=120, window_seconds=60)
def recommended_opportunities_route():
    user = auth.get_current_user()
    if user:
        profile = database.get_user_profile(user["id"])
    else:
        # Guest preview uses only the current session's own scans (never other visitors' scans)
        guest_tok = _get_current_guest_session_token()
        scans = database.get_recent_scans(limit=1, user_id=None, session_token=guest_tok)
        profile = {}
        if scans:
            full_scan = database.get_scan_by_id(scans[0]["id"], user_id=None, session_token=guest_tok)
            details = (full_scan or {}).get("details") or {}
            profile = {
                "resume_skills": details.get("skills") or ((details.get("analysis_result") or {}).get("candidate") or {}).get("skills") or [],
                "preferred_roles": [scans[0]["target_role"]] if scans[0].get("target_role") else [],
                "experience_level": "Fresher",
            }
    data = recommender.compute_recommendations(profile)
    return jsonify({"status": "success", **data}), 200


@app.route("/api/opportunities/<int:opp_id>", methods=["GET"])
def get_discovered_opportunity_route(opp_id):
    opp = database.get_discovered_opportunity_by_id(opp_id)
    if not opp:
        return jsonify({"status": "error", "message": "Opportunity not found."}), 404
    return jsonify({"status": "success", "opportunity": opp}), 200


@app.route("/api/opportunities/<int:opp_id>/report", methods=["POST"])
@auth.login_required
@auth.rate_limit("opp_report", limit=10, window_seconds=60)
def report_opportunity_route(opp_id):
    opp = database.get_discovered_opportunity_by_id(opp_id)
    if not opp:
        return jsonify({"status": "error", "message": "Opportunity not found."}), 404
    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    data = data or {}
    reason = (data.get("reason") or "").strip()
    if not reason or len(reason) > 150:
        return jsonify({"status": "error", "message": "Please provide a brief reason (1-150 chars)."}), 400
    details = (data.get("details") or "").strip()[:1000]
    user = auth.get_current_user()
    report_id = database.report_opportunity(opp_id, user["id"], reason, details)
    database.log_audit_event(user["id"], "opportunity_reported", "opportunity", opp_id, request.remote_addr)
    return jsonify({"status": "success", "report_id": report_id, "message": "Report submitted. Thank you for helping verify listings."}), 201


@app.route("/api/opportunities/sync", methods=["POST"])
@auth.admin_required
@auth.rate_limit("opp_sync", limit=10, window_seconds=60)
def sync_all_opportunities_route():
    user = auth.get_current_user()
    payload = request.get_json(silent=True) or {}
    inc_arg = request.args.get("incremental")
    incremental = payload.get("incremental", True) if inc_arg is None else (inc_arg != "0" and inc_arg.lower() != "false")
    result = sync_service.sync_all_sources(incremental=bool(incremental))
    if result.get("status") == "busy":
        return jsonify({"status": "error", "message": result["message"]}), 409
    database.log_audit_event(user["id"], "sync_all", "sync", "all", request.remote_addr)
    return jsonify({"status": "success", **result}), 200


@app.route("/api/opportunities/sync/<source_id>", methods=["POST"])
@auth.admin_required
@auth.rate_limit("opp_sync_one", limit=20, window_seconds=60)
def sync_single_opportunity_source_route(source_id):
    if not re.match(r"^[a-z0-9_]{1,50}$", source_id or ""):
        return jsonify({"status": "error", "message": "Invalid source ID format."}), 400
    user = auth.get_current_user()
    payload = request.get_json(silent=True) or {}
    inc_arg = request.args.get("incremental")
    incremental = payload.get("incremental", True) if inc_arg is None else (inc_arg != "0" and inc_arg.lower() != "false")
    result = sync_service.sync_source(source_id, incremental=bool(incremental))
    if result.get("status") == "not_found":
        return jsonify({"status": "error", "message": "Unknown source ID."}), 404
    opportunity_aggregator.refresh_freshness_and_expirations()
    database.log_audit_event(user["id"], "sync_source", "source", source_id, request.remote_addr)
    return jsonify({"status": "success", "result": result}), 200


@app.route("/api/opportunities/sync/status", methods=["GET"])
@auth.admin_required
def sync_status_route():
    status = database.get_sync_status(include_sensitive=True)
    return jsonify({"status": "success", **status}), 200


@app.route("/api/admin/audit-logs", methods=["GET"])
@auth.admin_required
def admin_audit_logs_route():
    logs = database.get_audit_logs(limit=100)
    return jsonify({"status": "success", "audit_logs": logs}), 200


@app.route("/health", methods=["GET"])
@app.route("/api/health", methods=["GET"])
def health_check_route():
    db_health = database.check_database_health()
    ok = bool(db_health.get("ok"))
    return jsonify({
        "status": "healthy" if ok else "degraded",
        "database": {"ok": ok, "latency_ms": db_health.get("latency_ms")},
        "uptime_seconds": auth.metrics.snapshot().get("uptime_seconds", 0),
    }), (200 if ok else 503)


@app.route("/api/admin/health", methods=["GET"])
@auth.admin_required
def admin_health_route():
    db_health = database.check_database_health()
    sync_summary = database.get_sync_status(include_sensitive=True)
    cfg = auth.validate_runtime_config(strict=False)
    sources = sync_summary.get("sources") or []
    failing_sources = [
        {"id": s["id"], "name": s["name"], "last_error": s.get("last_error")}
        for s in sources
        if s.get("last_sync_status") == "failed"
    ]
    last_sync_times = [s.get("last_success_at") for s in sources if s.get("last_success_at")]
    return jsonify({
        "status": "success" if db_health.get("ok") else "degraded",
        "database": db_health,
        "metrics": auth.metrics.snapshot(),
        "aggregation": {
            "active_opportunities": sync_summary.get("active_opportunities", 0),
            "total_opportunities": sync_summary.get("total_opportunities", 0),
            "automated_sources": sum(1 for s in sources if s.get("integration_mode") != "external_search"),
            "failing_sources": failing_sources,
            "last_successful_sync": max(last_sync_times) if last_sync_times else None,
        },
        "runtime_config": cfg,
    }), (200 if db_health.get("ok") else 503)


# ==========================================
# USER APPLICATIONS & ANALYTICS ROUTES (STAGE 6, 7, 10)
# ==========================================

def _validate_date_optional(val, field_name):
    if val in (None, ""):
        return None, None
    if not isinstance(val, str):
        return None, f"Invalid format for {field_name}"
    val = val.strip()
    if not val:
        return None, None
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
        return None, f"{field_name} must be in YYYY-MM-DD format"
    try:
        dt = datetime.strptime(val, "%Y-%m-%d")
        return dt.strftime("%Y-%m-%d"), None
    except ValueError:
        return None, f"{field_name} is not a valid calendar date"


def _validate_application_payload(data: dict, is_create: bool = True, existing_app: dict = None):
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object."

    cleaned = {}

    # Optional link to discovered opportunity
    if "opportunity_id" in data and data["opportunity_id"] not in (None, ""):
        try:
            opp_id = int(data["opportunity_id"])
            opp = database.get_discovered_opportunity_by_id(opp_id)
            if not opp:
                return None, "Referenced opportunity does not exist."
            cleaned["opportunity_id"] = opp_id
            if is_create:
                cleaned.setdefault("company", opp["company_name"])
                cleaned.setdefault("position", opp["title"])
                cleaned.setdefault("original_platform", opp["source_name"])
                cleaned.setdefault("employment_type", opp["employment_type"])
                cleaned.setdefault("work_mode", opp["work_mode"])
                cleaned.setdefault("location", opp["location"])
                cleaned.setdefault("application_url", opp["application_url"])
                cleaned.setdefault("original_listing_url", opp["original_listing_url"])
                if opp.get("deadline"):
                    cleaned.setdefault("deadline", opp["deadline"])
        except (TypeError, ValueError):
            return None, "opportunity_id must be an integer."

    if is_create or "company" in data:
        company = data.get("company") if "company" in data else cleaned.get("company", "")
        if not isinstance(company, str) or not company.strip():
            return None, "Company is required."
        if len(company.strip()) > 120:
            return None, "Company must not exceed 120 characters."
        cleaned["company"] = company.strip()

    if is_create or "position" in data:
        position = data.get("position") if "position" in data else cleaned.get("position", "")
        if not isinstance(position, str) or not position.strip():
            return None, "Position is required."
        if len(position.strip()) > 200:
            return None, "Position must not exceed 200 characters."
        cleaned["position"] = position.strip()

    if "original_platform" in data:
        plat = str(data.get("original_platform") or "Direct").strip() or "Direct"
        if len(plat) > 80:
            return None, "Platform must not exceed 80 characters."
        cleaned["original_platform"] = plat

    if "employment_type" in data:
        et = str(data.get("employment_type") or "Unknown").strip()
        if et not in database.EMPLOYMENT_TYPES:
            return None, "Invalid employment_type."
        cleaned["employment_type"] = et

    if "work_mode" in data:
        wm = str(data.get("work_mode") or "Not specified").strip()
        if wm not in database.WORK_MODES:
            return None, "Invalid work_mode."
        cleaned["work_mode"] = wm

    if "location" in data:
        cleaned["location"] = str(data.get("location") or "").strip()[:150]

    for url_field in ("application_url", "original_listing_url"):
        if url_field in data:
            raw_url = data.get(url_field)
            if raw_url in (None, ""):
                cleaned[url_field] = None
            elif not auth.is_safe_http_url(raw_url):
                return None, f"{url_field} must be a valid http or https URL."
            else:
                cleaned[url_field] = raw_url.strip()

    if "current_status" in data:
        st = str(data.get("current_status") or "").strip()
        if st not in database.APPLICATION_STATUSES:
            return None, f"Invalid status. Must be one of: {', '.join(database.APPLICATION_STATUSES)}"
        cleaned["current_status"] = st
    elif is_create:
        cleaned["current_status"] = "Saved"

    for date_field in ("saved_date", "applied_date", "deadline", "assessment_date", "interview_date", "follow_up_date"):
        if date_field in data:
            parsed_d, err = _validate_date_optional(data.get(date_field), date_field)
            if err:
                return None, err
            cleaned[date_field] = parsed_d

    eff_applied = cleaned.get("applied_date") if "applied_date" in cleaned else (existing_app or {}).get("applied_date")
    eff_deadline = cleaned.get("deadline") if "deadline" in cleaned else (existing_app or {}).get("deadline")
    if eff_applied and eff_deadline and eff_deadline < eff_applied:
        return None, "Deadline cannot be earlier than applied date."

    for text_field, max_len in (
        ("notes", 3000),
        ("recruiter_name", 120),
        ("recruiter_email", 150),
        ("recruiter_notes", 1500),
        ("offer_details", 1500),
        ("status_note", 500),
    ):
        if text_field in data:
            val = data.get(text_field)
            if val in (None, ""):
                cleaned[text_field] = None
            elif not isinstance(val, str):
                return None, f"{text_field} must be a string."
            elif len(val) > max_len:
                return None, f"{text_field} must not exceed {max_len} characters."
            else:
                cleaned[text_field] = val.strip() or None

    return cleaned, None


def _sanitize_csv_cell(value):
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@app.route("/api/applications", methods=["GET"])
@auth.login_required
@auth.rate_limit("apps_read", limit=120, window_seconds=60)
def list_applications_route():
    user = auth.get_current_user()
    filters = {
        "status": request.args.get("status", "All").strip() or "All",
        "employment_type": request.args.get("employment_type", "All").strip() or "All",
        "work_mode": request.args.get("work_mode", "All").strip() or "All",
        "search": request.args.get("search", "").strip(),
        "sort": request.args.get("sort", "updated").strip() or "updated",
    }
    apps = database.get_applications(user["id"], filters)
    return jsonify({"status": "success", "count": len(apps), "applications": apps}), 200


@app.route("/api/applications", methods=["POST"])
@auth.login_required
@auth.rate_limit("apps_write", limit=60, window_seconds=60)
def create_application_route():
    user = auth.get_current_user()
    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    data = data or {}

    cleaned, err = _validate_application_payload(data, is_create=True)
    if err:
        return jsonify({"status": "error", "message": err}), 400

    app_id = database.create_application(user["id"], cleaned)
    created = database.get_application_by_id(user["id"], app_id)
    database.log_audit_event(user["id"], "application_created", "application", app_id, request.remote_addr)
    return jsonify({"status": "success", "id": app_id, "application": created, "message": "Application saved."}), 201


@app.route("/api/applications/<int:app_id>", methods=["GET"])
@auth.login_required
def get_application_route(app_id):
    user = auth.get_current_user()
    item = database.get_application_by_id(user["id"], app_id)
    if not item:
        return jsonify({"status": "error", "message": "Application not found."}), 404
    return jsonify({"status": "success", "application": item}), 200


@app.route("/api/applications/<int:app_id>", methods=["PATCH", "PUT"])
@auth.login_required
@auth.rate_limit("apps_write", limit=60, window_seconds=60)
def update_application_route(app_id):
    user = auth.get_current_user()
    existing = database.get_application_by_id(user["id"], app_id)
    if not existing:
        return jsonify({"status": "error", "message": "Application not found."}), 404

    data = request.get_json(silent=True)
    if request.is_json and data is None:
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400
    data = data or {}

    cleaned, err = _validate_application_payload(data, is_create=False, existing_app=existing)
    if err:
        return jsonify({"status": "error", "message": err}), 400
    if not cleaned:
        return jsonify({"status": "error", "message": "No valid fields provided to update."}), 400

    database.update_application(user["id"], app_id, cleaned)
    updated = database.get_application_by_id(user["id"], app_id)
    database.log_audit_event(user["id"], "application_updated", "application", app_id, request.remote_addr)
    return jsonify({"status": "success", "application": updated, "message": "Application updated."}), 200


@app.route("/api/applications/<int:app_id>", methods=["DELETE"])
@auth.login_required
@auth.rate_limit("apps_write", limit=60, window_seconds=60)
def delete_application_route(app_id):
    user = auth.get_current_user()
    deleted = database.delete_application(user["id"], app_id)
    if not deleted:
        return jsonify({"status": "error", "message": "Application not found."}), 404
    database.log_audit_event(user["id"], "application_deleted", "application", app_id, request.remote_addr)
    return jsonify({"status": "success", "message": "Application deleted."}), 200


@app.route("/api/applications/<int:app_id>/history", methods=["GET"])
@auth.login_required
def application_history_route(app_id):
    user = auth.get_current_user()
    hist = database.get_application_history(user["id"], app_id)
    if hist is None:
        return jsonify({"status": "error", "message": "Application not found."}), 404
    return jsonify({"status": "success", "history": hist}), 200


@app.route("/api/applications/analytics", methods=["GET"])
@auth.login_required
def application_analytics_route():
    user = auth.get_current_user()
    window = (request.args.get("window") or "all").strip().lower()
    if window not in ("7d", "30d", "90d", "all"):
        return jsonify({"status": "error", "message": "window must be one of: 7d, 30d, 90d, all"}), 400
    analytics = database.get_application_analytics(user["id"], window=window)
    return jsonify({"status": "success", "analytics": analytics}), 200


@app.route("/api/applications/export", methods=["GET"])
@auth.login_required
def export_applications_csv():
    user = auth.get_current_user()
    filters = {
        "status": request.args.get("status", "All").strip() or "All",
        "employment_type": request.args.get("employment_type", "All").strip() or "All",
        "work_mode": request.args.get("work_mode", "All").strip() or "All",
        "search": request.args.get("search", "").strip(),
        "sort": request.args.get("sort", "updated").strip() or "updated",
    }
    apps = database.get_applications(user["id"], filters)

    si = io.StringIO()
    si.write("\ufeff")
    writer = csv.writer(si)
    writer.writerow([
        "ID", "Company", "Position", "Source / Platform", "Employment Type", "Work Mode",
        "Location", "Status", "Saved Date", "Applied Date", "Deadline", "Assessment Date",
        "Interview Date", "Follow-up Date", "Application URL", "Notes", "Updated At",
    ])
    for item in apps:
        writer.writerow([
            item.get("id") or "",
            _sanitize_csv_cell(item.get("company")),
            _sanitize_csv_cell(item.get("position")),
            _sanitize_csv_cell(item.get("original_platform")),
            _sanitize_csv_cell(item.get("employment_type")),
            _sanitize_csv_cell(item.get("work_mode")),
            _sanitize_csv_cell(item.get("location")),
            _sanitize_csv_cell(item.get("current_status")),
            _sanitize_csv_cell(item.get("saved_date")),
            _sanitize_csv_cell(item.get("applied_date")),
            _sanitize_csv_cell(item.get("deadline")),
            _sanitize_csv_cell(item.get("assessment_date")),
            _sanitize_csv_cell(item.get("interview_date")),
            _sanitize_csv_cell(item.get("follow_up_date")),
            _sanitize_csv_cell(item.get("application_url")),
            _sanitize_csv_cell(item.get("notes")),
            _sanitize_csv_cell(item.get("updated_at")),
        ])

    return Response(
        si.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=career_compass_applications.csv",
            "Content-Type": "text/csv; charset=utf-8",
        },
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        sync_service.start_background_scheduler()
    print(f"Starting Career Compass Server on http://127.0.0.1:{port} ...")
    app.run(debug=debug, host="127.0.0.1", port=port)
