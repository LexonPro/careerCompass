# Career Compass — Complete System & Architecture Documentation

> **Project**: Career Compass — AI-Powered Career Guidance, Resume Audit, Live Opportunity Discovery & Application Tracker  
> **Program**: B.Tech Computer Science & Engineering (Data Science), 2026 Batch  
> **Institution**: G. L. Bajaj Institute of Technology & Management, Greater Noida  
> **Author**: Shikhar Maurya (Individual Project)  

---

## 1. Overview & Problem Solved

Career Compass unifies three workflows for engineering students and early-career candidates inside a single web application:

1. **Resume Audit & Role Benchmarking**: Extracts structured data from PDF, DOCX, or TXT resumes, classifies candidate profile fit across 6 technical tracks using a trained TF-IDF + scikit-learn classifier, aligns resumes against role taxonomies and optional custom job descriptions (JDs), and generates an actionable improvement report + study roadmap.
2. **Live Opportunity Discovery**: Aggregates verified internships, full-time roles, part-time roles, contracts, fellowships, apprenticeships, and graduate programs from official company ATS boards (Greenhouse, Lever, Ashby), public feeds (Remotive, Arbeitnow, Jobicy, Himalayas, Unstop), optional partner APIs/RSS feeds, and deep-linked external search portals, with strict normalization, deduplication, and server-side multi-select filtering.
3. **Application Pipeline Tracking & Analytics**: Provides an authenticated, user-isolated Kanban & Table workspace across 9 lifecycle stages (`Saved` through `Offer Received` / `Rejected` / `Withdrawn`) with immutable transition history, assessment/interview reminders, notes, CSV export, explainable profile-based job recommendations, and real-time analytics.

---

## 2. System Architecture & Technology Stack

```mermaid
flowchart LR
    UI["Browser Client\n(HTML5, Graphite CSS, Vanilla ES6, Inline SVG)"] -->|"HTTPS / Session Cookie + X-CSRF-Token"| Flask["Flask Server (app.py)"]
    Flask --> Auth["Security Layer (auth.py)\nRBAC, scrypt, CSRF, SSRF & Rate Limiter"]
    Flask --> Resume["Resume Pipeline\nparser_engine.py + ats_engine.py"]
    Flask --> Discovery["Discovery & Sync\nsync_service.py + opportunity_aggregator.py"]
    Flask --> Recs["Recommender\nrecommender.py"]
    Flask --> Mentor["Career Mentor\nai_chatbot.py (Gemini / Rule Engine)"]
    Resume --> Models["Trained ML Artifacts\n(models/*.joblib, skill_vocab.json)"]
    Resume --> DB["SQLite3 Database (database.py)\nForward-Only Migrations (migrations.py)"]
    Discovery --> DB
    Recs --> DB
    Auth --> DB
```

| Layer | Technologies | Responsibilities |
| :--- | :--- | :--- |
| **Frontend UI** | Semantic HTML5, CSS Custom Properties (Graphite Dark & Light tokens), Vanilla ES6 JavaScript, inline SVG charts & circular gauges | 6-tab workspace shell (`Overview`, `Resume Analyzer`, `Explore Opportunities`, `My Applications`, `Analytics`, `Preferences`), responsive mobile drawers, automatic `X-CSRF-Token` fetch attachment |
| **Backend Server** | Python 3.11+, Flask `>=3.1.3`, Werkzeug `>=3.1.9` | REST API routing, session cookies (`cc_session`), CSP/CORS headers, multipart upload handling (10 MB limit), CSV export |
| **NLP & ML** | `scikit-learn >=1.9.1`, `joblib >=1.6.0`, `spacy >=3.8.16` (`en_core_web_sm`), `PyMuPDF >=1.28.2`, `python-docx >=1.2.0` | PDF/DOCX/TXT ingestion, boundary-safe tech skill + alias matching, TF-IDF cosine similarity, 6-role probability classifier |
| **Database** | SQLite3 with `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 10000` | Versioned forward-only schema (`schema_migrations`), indexed opportunity & application tables, immutable status transition & audit logs |
| **AI Mentor** | `google-generativeai >=0.8.6` (`gemini-2.5-flash` / `2.0-flash` / `1.5-flash`) + offline fallback engine | Interactive career Q&A, resume advice, and 10-question interview prep kits |

---

## 3. Repository Structure

| File / Directory | Role |
| :--- | :--- |
| [`app.py`](file:///home/lexon/Project/careerCompass/app.py) | Flask entry point (~1,092 lines): routes, origin/CSRF guard, security headers, CORS, error handlers, startup scheduler |
| [`auth.py`](file:///home/lexon/Project/careerCompass/auth.py) | `.env` loader, secret management, password complexity & scrypt hashing, constant-time verify, `user`/`admin` RBAC decorators, CSRF helpers, SSRF validator, bounded sliding-window rate limiter |
| [`database.py`](file:///home/lexon/Project/careerCompass/database.py) | SQLite connection helper, user/profile CRUD, scan session ownership isolation, multi-select opportunity queries, application CRUD + history, analytics aggregation, audit logging |
| [`migrations.py`](file:///home/lexon/Project/careerCompass/migrations.py) | Idempotent migrations (`001` through `003`) and 24-source registry seed list |
| [`opportunity_aggregator.py`](file:///home/lexon/Project/careerCompass/opportunity_aggregator.py) | HTML stripping, strict employment type & work mode normalization, currency/INR bracket parsing, SHA-256 deduplication (`dedup_key`, `also_seen_on`), expiration & stale verification updater |
| [`sync_service.py`](file:///home/lexon/Project/careerCompass/sync_service.py) | Connectors for Greenhouse, Lever, Ashby, Remotive, Arbeitnow, Jobicy, Himalayas, Unstop, Adzuna, JSearch, and RSS/Atom feeds with retries, error sanitization, and APScheduler-free background thread |
| [`recommender.py`](file:///home/lexon/Project/careerCompass/recommender.py) | Explainable profile-to-opportunity scorer generating reason lists and disclaimer-tagged estimated match scores |
| [`parser_engine.py`](file:///home/lexon/Project/careerCompass/parser_engine.py) | PDF/DOCX/TXT signature & zip-bomb validation, table-aware DOCX extraction, contact/URL regexes, skill & alias taxonomy matcher |
| [`ats_engine.py`](file:///home/lexon/Project/careerCompass/ats_engine.py) | ML role classifier loader, hybrid TF-IDF similarity, core/optional/JD gap calculation, ATS & readiness formulas, improvement tips |
| [`train_kaggle_model.py`](file:///home/lexon/Project/careerCompass/train_kaggle_model.py) | Training pipeline consuming `data/kaggle_resume_dataset.csv` and exporting classifier artifacts into `models/` |
| [`ai_chatbot.py`](file:///home/lexon/Project/careerCompass/ai_chatbot.py) | Career Mentor prompt sanitization, Gemini `system_instruction` separation, and structured 10-question interview prep fallback |
| [`templates/index.html`](file:///home/lexon/Project/careerCompass/templates/index.html) | Accessible 6-panel workspace markup, modal dialogs, mobile filter drawer, CSRF meta tag |
| [`static/js/app.js`](file:///home/lexon/Project/careerCompass/static/js/app.js) | Client-side state, CSRF fetch wrapper, theme persistence, debounced Explore filters, Kanban drag-and-drop + table views, inline SVG trend/timeline charts |
| [`static/css/style.css`](file:///home/lexon/Project/careerCompass/static/css/style.css) | Graphite Dark & Light design system, 4px spacing scale, nested radii, tabular monospace telemetry, print stylesheet |
| [`test_app.py`](file:///home/lexon/Project/careerCompass/test_app.py) | 14 automated unit, integration, filter-matrix, RBAC, CSRF, scan-privacy/IDOR, SSRF, and upload-security tests |
| [`career_compass.db`](file:///home/lexon/Project/careerCompass/career_compass.db) | Local SQLite database (migrated to v3 with preseeded taxonomies and synced opportunities) |
| `models/` | Serialized `role_classifier.joblib`, `tfidf_vectorizer.joblib`, `skill_vocab.json`, `training_summary.json` |

---

## 4. Core Features & Algorithms

### 4.1 Resume Parser & Security Validation (`parser_engine.py`)
- **Supported Uploads**: `.pdf`, `.docx`, `.txt` up to `10 MB` (`MAX_CONTENT_LENGTH`).
- **Pre-parse Safety Checks**:
  - `.pdf`: requires `%PDF-` signature and rejects documents exceeding `30` pages.
  - `.docx`: requires `PK` archive header and inspects `zipfile.ZipFile` entries (`<= 500` entries, total uncompressed size `<= 25 MB`) before passing to `python-docx`.
  - `.txt`: rejects binary files containing null bytes (`\x00`) in the leading 8 KB.
  - Extracted text is capped at `120,000` characters.
- **Extraction**: Extracts candidate name (leading header heuristics + `spaCy` `PERSON` NER fallback), email, phone, LinkedIn/GitHub handles, section segmentation (`summary`, `education`, `experience`, `internships`, `projects`, `skills`, `certifications`), explicit `degree`/`college`/`graduation_year`, categorized normalized skills (`programming_languages`, `frameworks`, `databases_cloud`, `tools`, `concepts_and_data`), weak action phrases, repeated bullets, metrics count, and layout-aware multi-column PDF blocks + DOCX header/footer text while detecting scanned/image-only PDFs with an explicit OCR limitation warning.

### 4.2 ATS Scoring, Custom JD Alignment & ML Role Classifier (`ats_engine.py`, `models/`)
- **ML Role Classifier**: Trained on [`data/kaggle_resume_dataset.csv`](file:///home/lexon/Project/careerCompass/data/kaggle_resume_dataset.csv) (`60` curated samples, `1,723` features, `91.67%` validation accuracy per [`models/training_summary.json`](file:///home/lexon/Project/careerCompass/models/training_summary.json)) across 6 target categories:
  - `AI/ML Engineer`
  - `Data Engineer`
  - `Data Scientist`
  - `DevOps Engineer`
  - `Full Stack Developer`
  - `Software Development Engineer (SDE)`
- **Hybrid TF-IDF Similarity**: Combines global model vectorizer similarity (`0.6`) and pairwise n-gram TF-IDF similarity (`0.4`) against target role descriptions and optional custom job descriptions.
- **Transparent Uninflated Scoring (0–100, zero arbitrary multipliers or artificial floors)**:
  - **Components (`score_breakdown`)**: `technical_skill_alignment` (`0.80 * core + 0.20 * optional`), `job_description_relevance` (custom JD skill coverage + normalized TF-IDF cosine similarity), `resume_structure` (contact info `0–35`, essential sections `0–50`, word-count balance `0–15`), `project_and_experience_relevance` (projects/experience depth `0–35`, relevant evidenced skills `0–25`, metrics `0–25`, strong action verbs `0–15`), `readability_and_formatting` (bullets `0–40`, active vs weak verbs `0–30`, non-repetition `0–30`), and `important_missing_information`.
  - **Job Compatibility Score (`ats_score`)**: `0.38 * jd_relevance + 0.32 * technical_alignment + 0.20 * project_exp + 0.10 * structure` (with custom JD), or `0.45 * technical_alignment + 0.25 * role_relevance + 0.20 * project_exp + 0.10 * structure`.
  - **Resume Quality Score (`readiness_score`)**: `0.30 * technical_alignment + 0.25 * project_exp + 0.25 * structure + 0.20 * readability_formatting`.
  - Tagged explicitly as an automated heuristic benchmark (`score_methodology.disclaimer`) rather than an actual employer ATS outcome.

### 4.3 Opportunity Discovery, Normalization & Source Registry (`opportunity_aggregator.py`, `sync_service.py`)
- **Strict Classification**:
  - **Employment Types**: `Internship`, `Full-time`, `Part-time`, `Contract`, `Freelance`, `Apprenticeship`, `Fellowship`, `Graduate Program`, `Unknown`. Graduate programs, apprenticeships, fellowships, part-time, and contract roles are kept distinct and never coerced into internships or permanent full-time roles; missing labels stay `Unknown`.
  - **Work Modes**: `Remote`, `Hybrid`, `On-site`, `Not specified` — modeled orthogonally to employment type while preserving geographic constraints (e.g., `Remote - India`, `Remote (Worldwide)`).
  - **Deduplication**: Normalizes canonical URLs (stripping `www.`, trailing slashes, and tracking params while retaining job ID params like `gh_jid`), minor title formatting variations (`normalize_title_for_dedup()`), company legal suffixes (`normalize_company_for_dedup()`), and city aliases into a SHA-256 `dedup_key` plus title/company compatibility guards (`are_titles_compatible_for_url_dedup()`). Cross-platform matches and reposted vacancies merge cleanly without collapsing genuinely distinct vacancies, preserving primary `application_url` alongside `also_seen_on` links.
  - **Lifecycle & Sync Resilience**: Distinguishes five `lifecycle_status` states (`active`, `expired`, `closed`, `unverified`, `failed_verification`) alongside `graduation_years` extraction, paginated incremental connectors with `last_cursor` watermarks, and exponential retry backoff (`Retry-After`-aware) with strict failure isolation that never marks listings closed due to temporary upstream errors.

**All 24 Registered Sources (`opportunity_sources`)**:
- **Automated Public & Official Company APIs (8)**:
  1. `remotive` — Remotive (`https://remotive.com`)
  2. `arbeitnow` — Arbeitnow (`https://www.arbeitnow.com`)
  3. `jobicy` — Jobicy (`https://jobicy.com`)
  4. `himalayas` — Himalayas (`https://himalayas.app`)
  5. `greenhouse` — Official Company Career Pages (Greenhouse) (`stripe`, `databricks`, `gitlab`, `groww` by default)
  6. `lever` — Official Company Career Pages (Lever) (`meesho`, `cred`, `paytm`, `palantir`, `zoox` by default)
  7. `ashby` — Official Company Career Pages (Ashby) (`linear`, `ramp` by default)
  8. `unstop` — Unstop (`https://unstop.com`)
- **Configurable Partner & RSS/Atom Integrations (3)**:
  9. `adzuna` — Adzuna India (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ADZUNA_COUNTRY`)
  10. `jsearch` — JSearch Partner Aggregator (`RAPIDAPI_JSEARCH_KEY`)
  11. `university_research_rss` — University & Research Feeds (`CAREER_COMPASS_RSS_FEEDS`)
- **External-Search-Only Portals (13)** *(deep-linked safely without scraping auth/CAPTCHA-protected portals)*:
  `themuse` (The Muse), `internshala` (Internshala), `wellfound` (Wellfound), `linkedin` (LinkedIn Jobs), `indeed` (Indeed India), `naukri` (Naukri), `foundit` (Foundit), `yc_workatastartup` (YC Work at a Startup), `aicte` (AICTE Internship Portal), `ncs` (National Career Service), `gov_portals` (Government Internship Portals), `company_careers` (Official Company Career Portals), `university_research` (University & Research Career Pages).

### 4.4 Personalized Recommendations (`recommender.py`)
Performs pre-ranking eligibility filtering, deduplication, paginated candidate retrieval (`database.query_recommendation_candidates()`), and calibrated `0.0–100.0` explainable scoring (labeled `is_estimated_match=True` with non-guaranteed disclaimer):
- **Eligibility Filtering (`evaluate_eligibility()`)**: Screens active status & non-expired deadlines, explicit graduation/batch years (`extract_graduation_years()`), employment type, work mode, experience floors/seniority titles, and location + remote geo-eligibility—explicitly separating `ineligible` rejections from unknown/unspecified requirements (`eligible_unverified`).
- **Calibrated Scoring (`0–100`)**:
  - Technical skill overlap (`0–45.0`: `38.0` required skill coverage + depth, `7.0` preferred/nice-to-have skills)
  - Target role similarity (`0–22.0`: strong exact/synonym `22.0` or aligned multi-token `18.0`, weak partial `7.0`, isolated generic/conflicting tokens `0.0`)
  - Explicit (`15.0`) or role-inferred (`10.0`) domain match (`0–15.0`)
  - Verified preferences (`0–12.0`: employment type `+4.0`, work mode `+4.0`, location `+4.0`)
  - Verified experience & posting freshness (`0–6.0`: experience `+3.0`, recency `+1.0` to `+3.0`)
- **Explainable Output**: Returns `match_score`, `matching_skills`, `missing_required_skills`, `role_relevance`, `eligibility_status`, `eligibility_notes`, `score_breakdown`, and `match_reasons`.

### 4.5 My Applications & Analytics (`database.py`, `app.py`)
- **Lifecycle Stages (9)**: `Saved`, `Preparing Application`, `Applied`, `Online Assessment`, `Interview Scheduled`, `Interview Completed`, `Offer Received`, `Rejected`, `Withdrawn`.
- **Views & Persistence**: Kanban board with drag-and-drop + inline status selector, sortable/searchable Table view, full edit modal (deadlines, assessment/interview/follow-up dates, recruiter details, offer notes), immutable `application_status_history`, and UTF-8 BOM CSV export with formula-injection prefix neutralization (`=`, `+`, `-`, `@`, `\t`, `\r`).
- **Analytics Windows**: `7d`, `30d`, `90d`, and `all` calculating funnel counts, status/source/type breakdowns, daily timeline counts, upcoming events, and conversion rates (withheld when submitted count `< 3` to prevent misleading rates).

### 4.6 Frontend Architecture & Accessibility (`templates/index.html`, `static/css/style.css`, `static/js/app.js`)
- **Design System & Themes**: Built in responsive Vanilla ES6 + CSS custom properties supporting Graphite Dark and Light modes with restrained surfaces, strict CSP compliance (zero inline handlers or `<script>` tags), skip-to-content navigation, arrow-key tab navigation, focus-visible indicators, and `Escape` modal dismissal.
- **Transparency & Completeness Surfacing**: Overview and Preferences display real profile completeness progress; Resume Analyzer surfaces extracted education, detected vs missing sections, categorized skills, provenance metadata, all 5 weighted scorecard breakdowns, and toggleable calculation formulas; Explore displays eligibility pills, skill gap chips, and verification/lifecycle status badges.

---

## 5. Database Schema & Migrations (`migrations.py`)

Applied automatically on boot via `database.init_db()`:
- **Migration `001_discovery_and_applications`**: Creates `users`, `user_profiles`, `opportunity_sources`, `sync_logs`, `applications`, `application_status_history`, `opportunities`, `opportunity_reports`, `audit_logs`, adds `scans.user_id`, migrates any legacy Opportunity Radar records into `applications`, and creates 11 lookup indexes.
- **Migration `002_add_jobicy_himalayas_update_themuse`**: Seeds `jobicy` and `himalayas` connectors and transitions `themuse` to `external_search_only`.
- **Migration `003_security_rbac_and_isolation`**: Adds `users.role` (`NOT NULL DEFAULT 'user'`) and `scans.session_token` with index `idx_scans_user_session`.
- **Migration `004_phase3_aggregation_quality`**: Adds canonical URLs (`canonical_listing_url`, `canonical_application_url`), `graduation_years`, `lifecycle_status`, `missed_sync_count`, `verification_failure_count`, `repost_count`, `last_reposted_at`, source `last_cursor`/`consecutive_failures`, and `sync_logs` pagination/mode columns with idempotent backfill and indexes.
- **Migration `005_production_indexes`**: Adds composite covering index `idx_opp_active_posted` (`is_active, posted_at DESC, id DESC`), `idx_opp_active_deadline`, and `idx_apps_user_created` for fast pagination and analytics without temp B-tree sorts.
- **SQLite Reliability**: Runs in `PRAGMA journal_mode = WAL` + `PRAGMA synchronous = NORMAL` + `busy_timeout = 15000`, exposes `database.check_database_health()` (`PRAGMA quick_check(1)` + schema check) and consistent online snapshots via `database.backup_database()`.

Active SQLite tables (`13` total):
`users`, `user_profiles`, `scans`, `skills_taxonomy`, `opportunity_sources`, `opportunities`, `opportunity_reports`, `sync_logs`, `applications`, `application_status_history`, `audit_logs`, `schema_migrations`, `sqlite_sequence`.

---

## 6. Security Architecture

Implemented in [`auth.py`](file:///home/lexon/Project/careerCompass/auth.py), [`app.py`](file:///home/lexon/Project/careerCompass/app.py), [`database.py`](file:///home/lexon/Project/careerCompass/database.py), [`sync_service.py`](file:///home/lexon/Project/careerCompass/sync_service.py), [`parser_engine.py`](file:///home/lexon/Project/careerCompass/parser_engine.py), [`ai_chatbot.py`](file:///home/lexon/Project/careerCompass/ai_chatbot.py), [`templates/index.html`](file:///home/lexon/Project/careerCompass/templates/index.html), and [`static/js/app.js`](file:///home/lexon/Project/careerCompass/static/js/app.js):

- **Authentication & Passwords**:
  - Passwords hashed with explicit `scrypt` (`salt_length=16`). Registration requires 8–128 characters with uppercase, lowercase, and numeric characters, rejecting common weak strings and email-username reuse.
  - Login runs constant-time hash verification (`_DUMMY_PASSWORD_HASH`) even when an email does not exist, clears old session keys on login/register/logout, and issues 24-hour `cc_session` cookies (`HttpOnly`, `SameSite=Lax`, optional `Secure` via `CAREER_COMPASS_SECURE_COOKIES=1`).
- **Role-Based Access Control (RBAC) & Resource Isolation**:
  - Registration always forces `role="user"` (ignoring client-supplied role fields); administrator privileges are granted only via operator-configured `CAREER_COMPASS_ADMIN_EMAILS` or `database.set_user_role()`.
  - `@auth.admin_required` restricts `/api/opportunities/sync*` and `/api/admin/audit-logs` to admins (`401` anonymous, `403` non-admin, logged to `audit_logs`). Non-admin UI hides sync buttons.
  - Applications are strictly scoped to `WHERE user_id = ?`; resume scans are isolated to `user_id` for authenticated accounts or `SHA-256(session["guest_token"])` in `scans.session_token` for anonymous visitors (never exposing raw or hashed tokens in API responses, clearing `session_token` once claimed, and eliminating cross-user, guest-to-guest, and legacy unscoped scan IDOR).
- **CSRF, Origin & Security Headers**:
  - Every mutating request (`POST`, `PUT`, `PATCH`, `DELETE`) checks `Origin` (falling back to `Referer` when `Origin` is absent) against host/allowlist and validates `X-CSRF-Token` against `session["csrf_token"]` (automatically injected by `app.js` using `<meta name="csrf-token">` and auth payloads).
  - Reverse-proxy forwarding headers (`X-Forwarded-*`) are honored only when `CAREER_COMPASS_TRUST_PROXY=1` via Werkzeug `ProxyFix`; boot validation (`auth.validate_runtime_config(strict=...)`) rejects insecure defaults when `CAREER_COMPASS_PRODUCTION=1`.
  - Strict `Content-Security-Policy` (`script-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'self'`, `form-action 'self'`; zero inline `onclick`/`onerror` attributes), `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, conditional `Strict-Transport-Security`, and `Cache-Control: no-store, private` on sensitive endpoints (including `/api/analyze`, `/api/opportunities/recommended`, `/health`).
- **SSRF, XML XXE & Injection Defenses**:
  - External RSS feed URLs pass `auth.is_safe_external_fetch_url()` (HTTPS/HTTP only, no URL credentials, blocking loopback, private, link-local, multicast, and reserved IPs with redirects disabled and 5 MB response limits). XML parser rejects `<!DOCTYPE` and `<!ENTITY` declarations.
  - SQL queries use `?` placeholders with explicit allowlisted update columns and escaped `LIKE` clauses (`ESCAPE '\'`).
- **Rate Limiting, Database Error Handling & Telemetry**:
  - Memory-bounded sliding-window rate limiter (`MAX_BUCKETS = 10000`) guards auth (`register`/`login`), `/api/analyze`, `/api/chat`, `/api/profile`, `/api/opportunities*`, `/api/opportunities/*/report`, `/api/opportunities/sync*`, and `/api/applications*`, returning `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `Retry-After` headers.
  - `FLASK_DEBUG` defaults cleanly to `"0"` (`off`); `@app.errorhandler(sqlite3.Error)` returns sanitized JSON `503` responses without stack traces, and `auth.metrics` tracks HTTP status counts, P95 latency, resume parse failures, and sync error counts without logging PII.

---

## 7. REST API Reference

| Group | Method & Path | Access | Notes / Rate Limit |
| :--- | :--- | :--- | :--- |
| **Auth** | `GET /api/auth/csrf` | Public | Returns session `csrf_token` |
| | `POST /api/auth/register` | Public | Creates `user` account; claims guest scans (`15/min`) |
| | `POST /api/auth/login` | Public | Authenticates & rotates session (`20/min`) |
| | `POST /api/auth/logout` | Public | Clears session & rotates CSRF token |
| | `GET /api/auth/me` | Public | Current auth state, user, profile & `csrf_token` |
| **Profile** | `GET /api/profile` | Auth (`user`/`admin`) | Returns user and preferences |
| | `PUT`, `PATCH /api/profile` | Auth (`user`/`admin`) | Validates & updates preferences (`30/min`) |
| **Analyzer & Chat** | `GET /api/roles` | Public | Lists seeded role benchmarks (`skills_taxonomy`) |
| | `POST /api/analyze` | Public (session-scoped) | Parses upload/text, scores ATS/ML, saves scan (`20/min`) |
| | `GET /api/history` | Owner (`user_id` or `guest_token`) | Lists caller's recent scans (up to 15) |
| | `GET /api/history/<int:scan_id>` | Owner | Full scan & report (`404` if not owner) |
| | `DELETE /api/history/<int:scan_id>` | Owner | Deletes caller's scan (`404` if not owner) |
| | `POST /api/chat` | Public | Career Mentor / 10-question interview prep (`40/min`) |
| **Discovery** | `GET /api/opportunities`, `/search`, `/latest` | Public | Multi-select filter, sort & pagination (`120/min`) |
| | `GET /api/opportunities/sources` | Public (redacted) | Lists 24 sources + `active_opportunities` (`last_error`/`env` hidden unless `admin`, `120/min`) |
| | `GET /api/opportunities/recommended` | Public (own profile/session) | Explainable profile matches (`120/min`) |
| | `GET /api/opportunities/<int:opp_id>` | Public | Full normalized listing & provenance |
| | `POST /api/opportunities/<int:opp_id>/report` | Auth (`user`/`admin`) | Reports inaccurate listing (`10/min`) |
| **Admin** | `POST /api/opportunities/sync` | **Admin** (`403` for non-admin) | Runs full connector sync (`10/min`) |
| | `POST /api/opportunities/sync/<source_id>` | **Admin** | Runs single connector sync (`20/min`) |
| | `GET /api/opportunities/sync/status` | **Admin** | Returns source sync diagnostics & `recent_logs` |
| | `GET /api/admin/audit-logs` | **Admin** | Returns up to 100 security audit log entries |
| | `GET /api/admin/health` | **Admin** | DB WAL/size/schema version, HTTP & P95 latency metrics, sync status & runtime config |
| **Health** | `GET /health`, `GET /api/health` | Public | Minimal DB readiness ping & uptime (`200` healthy / `503` degraded; no secrets/PII) |
| **Applications** | `GET /api/applications` | Auth | Filters & sorts authenticated user's applications (`120/min`) |
| | `POST /api/applications` | Auth | Creates tracked application + initial history (`60/min`) |
| | `GET /api/applications/<int:app_id>` | Auth (owner) | Application details + status history |
| | `PATCH`, `PUT /api/applications/<int:app_id>` | Auth (owner) | Updates fields & appends status history (`60/min`) |
| | `DELETE /api/applications/<int:app_id>` | Auth (owner) | Deletes user's application (`60/min`) |
| | `GET /api/applications/<int:app_id>/history` | Auth (owner) | Returns status transition list |
| | `GET /api/applications/analytics` | Auth (owner) | Real metrics (`window=7d\|30d\|90d\|all`) |
| | `GET /api/applications/export` | Auth (owner) | Formula-sanitized CSV download |

---

## 8. Environment Variables (`.env.example`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CAREER_COMPASS_PRODUCTION` | `0` | Enforces strict boot check (requires env secret >= 32 chars & `FLASK_DEBUG=0`) |
| `CAREER_COMPASS_SECRET_KEY` | Auto `.flask_secret` (`0600`) | Flask session/CSRF signing secret (`>= 32` chars) |
| `CAREER_COMPASS_REQUIRE_ENV_SECRET` | `0` | Set `1` in production to fail startup if env secret is missing |
| `CAREER_COMPASS_SECURE_COOKIES` | `0` | Set `1` behind HTTPS to set `Secure` cookies and `Strict-Transport-Security` |
| `CAREER_COMPASS_TRUST_PROXY` | `0` | Enable `ProxyFix` only when deployed behind a trusted reverse proxy |
| `CAREER_COMPASS_ALLOWED_ORIGINS` | Empty (same-origin only) | Comma-separated CORS origin allowlist (wildcards ignored) |
| `CAREER_COMPASS_ADMIN_EMAILS` | Empty | Comma-separated email addresses granted `admin` role |
| `FLASK_DEBUG` | `0` | Debug mode (`0` off by default) |
| `PORT` | `5000` | HTTP server port |
| `CAREER_COMPASS_DB` | `./career_compass.db` | Override SQLite database path |
| `GEMINI_API_KEY` | Empty | Optional Gemini API key for Career Mentor AI |
| `CAREER_COMPASS_GREENHOUSE_BOARDS`, `_LEVER_BOARDS`, `_ASHBY_BOARDS` | Preconfigured boards | Comma-separated board slugs (`^[a-zA-Z0-9._-]{1,64}$`) |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ADZUNA_COUNTRY` | Empty / `in` | Optional Adzuna API integration |
| `RAPIDAPI_JSEARCH_KEY` | Empty | Optional JSearch aggregator key |
| `CAREER_COMPASS_RSS_FEEDS` | Empty | Comma-separated external RSS/Atom URLs |
| `CAREER_COMPASS_AUTO_SYNC_MINUTES`, `CAREER_COMPASS_DISABLE_SCHEDULER` | `360` / `0` | Background scheduler interval (`0` or `DISABLE=1` disables) |
| `CAREER_COMPASS_SYNC_MAX_PAGES`, `CAREER_COMPASS_RETRY_BACKOFF` | `3` / `0.6` | Pagination cap and exponential retry backoff base seconds for sync connectors |

---

## 9. Local Setup, Running & Verification

```bash
# 1. Create virtual environment and install dependencies
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm

# 2. Configure environment (recommended before production/admin usage)
cp .env.example .env

# 3. Initialize / migrate SQLite schema (optional; also runs automatically on boot)
python database.py

# 4. Run full automated unit, integration, and security suite (18 tests)
python -m unittest test_app.py -v

# 5. Start the web server (default port 5000, debug off)
python app.py
```

Running [`test_app.py`](file:///home/lexon/Project/careerCompass/test_app.py) uses an isolated temporary database via `CAREER_COMPASS_DB` and does not modify your working `career_compass.db`.
