import json
import sqlite3
from werkzeug.security import generate_password_hash


INITIAL_SOURCES = [
    # Automated Public Official Company & Aggregator APIs
    {
        "id": "remotive",
        "name": "Remotive",
        "category": "public_feed",
        "integration_mode": "api_integrated",
        "base_url": "https://remotive.com",
        "search_url_template": "https://remotive.com/remote-jobs?search={query}",
        "logo_url": "https://remotive.com/favicon.ico",
        "badge_text": "Official Public API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "arbeitnow",
        "name": "Arbeitnow",
        "category": "public_feed",
        "integration_mode": "api_integrated",
        "base_url": "https://www.arbeitnow.com",
        "search_url_template": "https://www.arbeitnow.com/jobs?search={query}",
        "logo_url": "https://www.arbeitnow.com/favicon.ico",
        "badge_text": "Official Public API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "jobicy",
        "name": "Jobicy",
        "category": "public_feed",
        "integration_mode": "api_integrated",
        "base_url": "https://jobicy.com",
        "search_url_template": "https://jobicy.com/jobs-remote?q={query}",
        "logo_url": "https://jobicy.com/favicon.ico",
        "badge_text": "Official Public API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "himalayas",
        "name": "Himalayas",
        "category": "public_feed",
        "integration_mode": "api_integrated",
        "base_url": "https://himalayas.app",
        "search_url_template": "https://himalayas.app/jobs?q={query}",
        "logo_url": "https://himalayas.app/favicon.ico",
        "badge_text": "Official Public API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "themuse",
        "name": "The Muse",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.themuse.com",
        "search_url_template": "https://www.themuse.com/search/jobs?q={query}",
        "logo_url": "https://www.themuse.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "greenhouse",
        "name": "Official Company Career Pages (Greenhouse)",
        "category": "official_api",
        "integration_mode": "api_integrated",
        "base_url": "https://boards.greenhouse.io",
        "search_url_template": "https://www.google.com/search?q=site:boards.greenhouse.io+{query}",
        "logo_url": "https://www.greenhouse.com/favicon.ico",
        "badge_text": "Company Career API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "lever",
        "name": "Official Company Career Pages (Lever)",
        "category": "official_api",
        "integration_mode": "api_integrated",
        "base_url": "https://jobs.lever.co",
        "search_url_template": "https://www.google.com/search?q=site:jobs.lever.co+{query}",
        "logo_url": "https://www.lever.co/favicon.ico",
        "badge_text": "Company Career API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "ashby",
        "name": "Official Company Career Pages (Ashby)",
        "category": "official_api",
        "integration_mode": "api_integrated",
        "base_url": "https://jobs.ashbyhq.com",
        "search_url_template": "https://www.google.com/search?q=site:jobs.ashbyhq.com+{query}",
        "logo_url": "https://www.ashbyhq.com/favicon.ico",
        "badge_text": "Company Career API",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    {
        "id": "unstop",
        "name": "Unstop",
        "category": "public_feed",
        "integration_mode": "api_integrated",
        "base_url": "https://unstop.com",
        "search_url_template": "https://unstop.com/internships?searchTerm={query}",
        "logo_url": "https://unstop.com/favicon.ico",
        "badge_text": "Public API / Search",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "never",
    },
    # Configurable Partner / RSS APIs
    {
        "id": "adzuna",
        "name": "Adzuna India",
        "category": "partner_api",
        "integration_mode": "configurable_api",
        "base_url": "https://www.adzuna.in",
        "search_url_template": "https://www.adzuna.in/search?q={query}&loc={location}",
        "logo_url": "https://www.adzuna.in/favicon.ico",
        "badge_text": "Partner API Key",
        "requires_env_vars": ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"],
        "is_enabled": 1,
        "last_sync_status": "not_configured",
    },
    {
        "id": "jsearch",
        "name": "JSearch (Partner Aggregator)",
        "category": "partner_api",
        "integration_mode": "configurable_api",
        "base_url": "https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch",
        "search_url_template": "https://www.google.com/search?q={query}+{location}+jobs",
        "logo_url": "",
        "badge_text": "Partner API Key",
        "requires_env_vars": ["RAPIDAPI_JSEARCH_KEY"],
        "is_enabled": 1,
        "last_sync_status": "not_configured",
    },
    {
        "id": "university_research_rss",
        "name": "University & Research Feeds (RSS/Atom)",
        "category": "rss_feed",
        "integration_mode": "rss_integrated",
        "base_url": "https://www.iisc.ac.in",
        "search_url_template": "https://www.google.com/search?q=site:.ac.in+OR+site:.edu+research+internship+{query}",
        "logo_url": "",
        "badge_text": "RSS / Atom Feed",
        "requires_env_vars": ["CAREER_COMPASS_RSS_FEEDS"],
        "is_enabled": 1,
        "last_sync_status": "not_configured",
    },
    # External-Search-Only Sources (No unauthorized scraping / auth bypass)
    {
        "id": "internshala",
        "name": "Internshala",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://internshala.com",
        "search_url_template": "https://internshala.com/internships/keywords-{query_slug}/",
        "logo_url": "https://internshala.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "wellfound",
        "name": "Wellfound",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://wellfound.com",
        "search_url_template": "https://wellfound.com/jobs?q={query}",
        "logo_url": "https://wellfound.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "linkedin",
        "name": "LinkedIn Jobs",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.linkedin.com/jobs",
        "search_url_template": "https://www.linkedin.com/jobs/search/?keywords={query}&location={location}",
        "logo_url": "https://www.linkedin.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "indeed",
        "name": "Indeed India",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://in.indeed.com",
        "search_url_template": "https://in.indeed.com/jobs?q={query}&l={location}",
        "logo_url": "https://in.indeed.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "naukri",
        "name": "Naukri",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.naukri.com",
        "search_url_template": "https://www.naukri.com/{query_slug}-jobs?k={query}",
        "logo_url": "https://www.naukri.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "foundit",
        "name": "Foundit",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.foundit.in",
        "search_url_template": "https://www.foundit.in/srp/results?query={query}&locations={location}",
        "logo_url": "https://www.foundit.in/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "yc_workatastartup",
        "name": "YC Work at a Startup",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.workatastartup.com",
        "search_url_template": "https://www.workatastartup.com/jobs?query={query}",
        "logo_url": "https://www.workatastartup.com/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "aicte",
        "name": "AICTE Internship Portal",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://internship.aicte-india.org",
        "search_url_template": "https://internship.aicte-india.org/",
        "logo_url": "https://internship.aicte-india.org/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "ncs",
        "name": "National Career Service (NCS)",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.ncs.gov.in",
        "search_url_template": "https://www.ncs.gov.in/Pages/Search.aspx?Keyword={query}",
        "logo_url": "https://www.ncs.gov.in/favicon.ico",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "gov_portals",
        "name": "Government Internship Portals",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://pminternship.mca.gov.in",
        "search_url_template": "https://pminternship.mca.gov.in/",
        "logo_url": "",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "company_careers",
        "name": "Official Company Career Portals",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://careers.google.com",
        "search_url_template": "https://www.google.com/search?q=%22careers%22+{query}+{location}",
        "logo_url": "",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
    {
        "id": "university_research",
        "name": "University & Research Career Pages",
        "category": "external_search_only",
        "integration_mode": "external_search_only",
        "base_url": "https://www.iitb.ac.in",
        "search_url_template": "https://www.google.com/search?q=site:.ac.in+research+internship+OR+fellowship+{query}",
        "logo_url": "",
        "badge_text": "External Search Only",
        "requires_env_vars": [],
        "is_enabled": 1,
        "last_sync_status": "external_only",
    },
]


def _get_table_columns(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cursor.fetchall()]


def _migration_001_discovery_and_applications(conn: sqlite3.Connection):
    """Creates users, profiles, unified discovery opportunities, sync logs, applications, status history, and audit logs."""
    cursor = conn.cursor()

    # 1. Users & Profiles
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_profiles (
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        preferred_domains TEXT NOT NULL DEFAULT '[]',
        preferred_roles TEXT NOT NULL DEFAULT '[]',
        preferred_locations TEXT NOT NULL DEFAULT '[]',
        preferred_work_modes TEXT NOT NULL DEFAULT '[]',
        preferred_employment_types TEXT NOT NULL DEFAULT '[]',
        resume_skills TEXT NOT NULL DEFAULT '[]',
        graduation_year INTEGER,
        experience_years REAL DEFAULT 0,
        experience_level TEXT DEFAULT 'Fresher',
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 2. Add user_id to scans if not already present (preserves existing scans)
    scan_cols = _get_table_columns(cursor, "scans")
    if scan_cols and "user_id" not in scan_cols:
        cursor.execute("ALTER TABLE scans ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE SET NULL")

    # 3. Opportunity Sources & Sync Logs
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS opportunity_sources (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        integration_mode TEXT NOT NULL,
        base_url TEXT NOT NULL,
        search_url_template TEXT NOT NULL,
        logo_url TEXT DEFAULT '',
        badge_text TEXT DEFAULT '',
        requires_env_vars TEXT NOT NULL DEFAULT '[]',
        is_enabled INTEGER NOT NULL DEFAULT 1,
        last_sync_status TEXT DEFAULT 'never',
        last_synced_at DATETIME,
        last_success_at DATETIME,
        last_fetched_count INTEGER DEFAULT 0,
        last_new_count INTEGER DEFAULT 0,
        last_updated_count INTEGER DEFAULT 0,
        last_rejected_count INTEGER DEFAULT 0,
        last_error TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sync_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_id TEXT NOT NULL REFERENCES opportunity_sources(id) ON DELETE CASCADE,
        status TEXT NOT NULL,
        records_fetched INTEGER DEFAULT 0,
        records_new INTEGER DEFAULT 0,
        records_updated INTEGER DEFAULT 0,
        records_rejected INTEGER DEFAULT 0,
        error_message TEXT,
        duration_ms INTEGER DEFAULT 0,
        started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        finished_at DATETIME
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sync_logs_source ON sync_logs(source_id, id DESC)")

    # 4. Applications & Immutable Status History
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        opportunity_id INTEGER,
        company TEXT NOT NULL,
        position TEXT NOT NULL,
        original_platform TEXT NOT NULL DEFAULT 'Direct',
        employment_type TEXT NOT NULL DEFAULT 'Unknown',
        work_mode TEXT NOT NULL DEFAULT 'Not specified',
        location TEXT DEFAULT '',
        application_url TEXT,
        original_listing_url TEXT,
        current_status TEXT NOT NULL DEFAULT 'Saved' CHECK (
            current_status IN (
                'Saved',
                'Preparing Application',
                'Applied',
                'Online Assessment',
                'Interview Scheduled',
                'Interview Completed',
                'Offer Received',
                'Rejected',
                'Withdrawn'
            )
        ),
        saved_date TEXT,
        applied_date TEXT,
        deadline TEXT,
        assessment_date TEXT,
        interview_date TEXT,
        follow_up_date TEXT,
        notes TEXT,
        recruiter_name TEXT,
        recruiter_email TEXT,
        recruiter_notes TEXT,
        offer_details TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_applications_user_status ON applications(user_id, current_status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_applications_user_updated ON applications(user_id, updated_at DESC)")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS application_status_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        previous_status TEXT,
        new_status TEXT NOT NULL,
        note TEXT,
        changed_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_app_history_app ON application_status_history(application_id, id ASC)")

    # 5. Migrate any legacy Radar rows from old `opportunities` schema before upgrading table
    opp_cols = _get_table_columns(cursor, "opportunities")
    if opp_cols and "external_id" not in opp_cols:
        cursor.execute("SELECT * FROM opportunities")
        legacy_rows = [dict(zip(opp_cols, r)) for r in cursor.fetchall()]
        if legacy_rows:
            cursor.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1")
            user_row = cursor.fetchone()
            if user_row:
                legacy_uid = user_row[0]
            else:
                cursor.execute(
                    "INSERT INTO users (email, full_name, password_hash) VALUES (?, ?, ?)",
                    ("legacy@careercompass.local", "Legacy Tracker User", generate_password_hash("migrated-account-reset-required")),
                )
                legacy_uid = cursor.lastrowid
                cursor.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (legacy_uid,))

            status_map = {
                "Saved": "Saved",
                "Applied": "Applied",
                "Under Review": "Applied",
                "Interviewing": "Interview Scheduled",
                "Offer": "Offer Received",
                "Rejected": "Rejected",
            }
            for row in legacy_rows:
                mapped_status = status_map.get(row.get("status"), "Saved")
                cat = row.get("category") or "Unknown"
                emp_type = "Internship" if cat == "Internship" else ("Full-time" if cat == "Job" else "Unknown")
                cursor.execute("""
                    INSERT INTO applications (
                        user_id, company, position, original_platform, employment_type,
                        application_url, current_status, saved_date, applied_date, deadline,
                        interview_date, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    legacy_uid,
                    row.get("company") or "Unknown",
                    row.get("title") or "Untitled Role",
                    row.get("platform") or "Direct",
                    emp_type,
                    row.get("opportunity_url"),
                    mapped_status,
                    (row.get("created_at") or "")[:10] or None,
                    row.get("applied_date"),
                    row.get("deadline"),
                    row.get("interview_date"),
                    row.get("notes"),
                    row.get("created_at"),
                    row.get("updated_at"),
                ))
                new_app_id = cursor.lastrowid
                cursor.execute("""
                    INSERT INTO application_status_history (application_id, user_id, previous_status, new_status, note)
                    VALUES (?, ?, NULL, ?, 'Migrated from Opportunity Radar')
                """, (new_app_id, legacy_uid, mapped_status))

        cursor.execute("DROP TABLE opportunities")

    # 6. Unified Opportunities Discovery Table (Stage 3.1)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS opportunities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        external_id TEXT NOT NULL,
        dedup_key TEXT NOT NULL,
        title TEXT NOT NULL,
        normalized_title TEXT NOT NULL,
        company_name TEXT NOT NULL,
        company_logo TEXT DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        responsibilities TEXT DEFAULT '',
        employment_type TEXT NOT NULL DEFAULT 'Unknown',
        original_employment_type TEXT DEFAULT '',
        work_mode TEXT NOT NULL DEFAULT 'Not specified',
        original_work_mode TEXT DEFAULT '',
        location TEXT NOT NULL DEFAULT 'Not specified',
        location_country TEXT DEFAULT '',
        geo_eligibility TEXT DEFAULT '',
        domain TEXT NOT NULL DEFAULT 'Other',
        required_skills TEXT NOT NULL DEFAULT '[]',
        stipend_min INTEGER,
        stipend_max INTEGER,
        salary_min INTEGER,
        salary_max INTEGER,
        currency TEXT DEFAULT 'INR',
        compensation_period TEXT DEFAULT 'unknown',
        compensation_text TEXT DEFAULT '',
        experience_required TEXT NOT NULL DEFAULT 'Not specified',
        experience_min_years REAL,
        experience_max_years REAL,
        source_id TEXT NOT NULL REFERENCES opportunity_sources(id),
        source_name TEXT NOT NULL,
        source_logo TEXT DEFAULT '',
        original_listing_url TEXT NOT NULL,
        application_url TEXT NOT NULL,
        company_career_url TEXT DEFAULT '',
        also_seen_on TEXT NOT NULL DEFAULT '[]',
        posted_at DATETIME,
        deadline TEXT,
        first_seen_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        last_verified_at DATETIME,
        last_synced_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        is_active INTEGER NOT NULL DEFAULT 1,
        verification_status TEXT NOT NULL DEFAULT 'verified',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(source_id, external_id)
    )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_emp_mode ON opportunities(is_active, employment_type, work_mode)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_domain ON opportunities(domain)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_location ON opportunities(location)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_source ON opportunities(source_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_posted ON opportunities(posted_at DESC)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_deadline ON opportunities(deadline)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_dedup ON opportunities(dedup_key)")

    # 7. Incorrect Listing Reports (Stage 5)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS opportunity_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        opportunity_id INTEGER NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        reason TEXT NOT NULL,
        details TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 8. Security Audit Logs (Stage 11)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        target_type TEXT,
        target_id TEXT,
        ip_address TEXT,
        details TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 9. Seed all 22 sources idempotently
    for src in INITIAL_SOURCES:
        cursor.execute("""
            INSERT OR IGNORE INTO opportunity_sources (
                id, name, category, integration_mode, base_url, search_url_template,
                logo_url, badge_text, requires_env_vars, is_enabled, last_sync_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            src["id"],
            src["name"],
            src["category"],
            src["integration_mode"],
            src["base_url"],
            src["search_url_template"],
            src["logo_url"],
            src["badge_text"],
            json.dumps(src["requires_env_vars"]),
            src["is_enabled"],
            src["last_sync_status"],
        ))


def _migration_002_add_jobicy_himalayas(conn: sqlite3.Connection):
    """Adds live Jobicy & Himalayas public feeds and marks retired unauthenticated The Muse endpoint external-only."""
    cursor = conn.cursor()
    for src in INITIAL_SOURCES:
        if src["id"] in ("jobicy", "himalayas"):
            cursor.execute("""
                INSERT OR IGNORE INTO opportunity_sources (
                    id, name, category, integration_mode, base_url, search_url_template,
                    logo_url, badge_text, requires_env_vars, is_enabled, last_sync_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                src["id"], src["name"], src["category"], src["integration_mode"],
                src["base_url"], src["search_url_template"], src["logo_url"],
                src["badge_text"], json.dumps(src["requires_env_vars"]),
                src["is_enabled"], src["last_sync_status"],
            ))
    cursor.execute("""
        UPDATE opportunity_sources
        SET category = 'external_search_only',
            integration_mode = 'external_search_only',
            badge_text = 'External Search Only',
            last_sync_status = 'external_only',
            last_error = NULL
        WHERE id = 'themuse'
    """)


def _migration_003_security_rbac_and_isolation(conn: sqlite3.Connection):
    """Adds RBAC roles on users and session isolation tokens on guest resume scans."""
    cursor = conn.cursor()

    user_cols = _get_table_columns(cursor, "users")
    if user_cols and "role" not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")

    scan_cols = _get_table_columns(cursor, "scans")
    if scan_cols and "session_token" not in scan_cols:
        cursor.execute("ALTER TABLE scans ADD COLUMN session_token TEXT")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_scans_user_session ON scans(user_id, session_token, id DESC)")


def _migration_004_phase3_aggregation_quality(conn: sqlite3.Connection):
    """
    Adds canonical URLs, extracted graduation years, lifecycle states, repost/miss tracking,
    and incremental sync cursor/failure tracking for Phase 3 aggregation quality.
    """
    cursor = conn.cursor()

    opp_cols = _get_table_columns(cursor, "opportunities")
    if opp_cols:
        opp_additions = [
            ("canonical_listing_url", "TEXT DEFAULT ''"),
            ("canonical_application_url", "TEXT DEFAULT ''"),
            ("graduation_years", "TEXT DEFAULT '[]'"),
            ("lifecycle_status", "TEXT NOT NULL DEFAULT 'active'"),
            ("missed_sync_count", "INTEGER NOT NULL DEFAULT 0"),
            ("verification_failure_count", "INTEGER NOT NULL DEFAULT 0"),
            ("repost_count", "INTEGER NOT NULL DEFAULT 0"),
            ("last_reposted_at", "DATETIME"),
        ]
        for col_name, col_def in opp_additions:
            if col_name not in opp_cols:
                cursor.execute(f"ALTER TABLE opportunities ADD COLUMN {col_name} {col_def}")

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_canon_list_url ON opportunities(canonical_listing_url)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_canon_app_url ON opportunities(canonical_application_url)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_lifecycle ON opportunities(lifecycle_status, is_active)")

        # Backfill lifecycle_status faithfully from existing verification_status & is_active flags
        cursor.execute("""
            UPDATE opportunities
            SET lifecycle_status = CASE
                WHEN is_active = 0 AND verification_status = 'closed' THEN 'closed'
                WHEN is_active = 0 OR verification_status = 'expired' THEN 'expired'
                WHEN verification_status IN ('stale', 'unverified') THEN 'unverified'
                WHEN verification_status = 'failed_verification' THEN 'failed_verification'
                ELSE 'active'
            END
        """)

        # Backfill canonical URLs, dedup keys, and explicit graduation years on existing rows
        rows = cursor.execute(
            "SELECT id, title, company_name, location, employment_type, description, original_listing_url, application_url "
            "FROM opportunities"
        ).fetchall()
        if rows:
            try:
                import opportunity_aggregator
                updates = []
                for r in rows:
                    oid, title, comp, loc, emp, desc, orig_u, app_u = r
                    can_list = opportunity_aggregator.canonicalize_url(orig_u or "")
                    can_app = opportunity_aggregator.canonicalize_url(app_u or orig_u or "")
                    grad_yrs = opportunity_aggregator.extract_graduation_years(title or "", desc or "")
                    norm_title = opportunity_aggregator.normalize_title_for_dedup(title or "")
                    dk = opportunity_aggregator.compute_dedup_key(title or "", comp or "", loc or "", emp or "Unknown")
                    updates.append((
                        can_list,
                        can_app,
                        json.dumps(grad_yrs),
                        norm_title[:200],
                        dk,
                        oid,
                    ))
                cursor.executemany(
                    "UPDATE opportunities SET canonical_listing_url = ?, canonical_application_url = ?, "
                    "graduation_years = ?, normalized_title = ?, dedup_key = ? WHERE id = ?",
                    updates,
                )
            except Exception:
                pass

    src_cols = _get_table_columns(cursor, "opportunity_sources")
    if src_cols:
        if "last_cursor" not in src_cols:
            cursor.execute("ALTER TABLE opportunity_sources ADD COLUMN last_cursor TEXT")
        if "consecutive_failures" not in src_cols:
            cursor.execute("ALTER TABLE opportunity_sources ADD COLUMN consecutive_failures INTEGER NOT NULL DEFAULT 0")

    log_cols = _get_table_columns(cursor, "sync_logs")
    if log_cols:
        if "sync_mode" not in log_cols:
            cursor.execute("ALTER TABLE sync_logs ADD COLUMN sync_mode TEXT DEFAULT 'incremental'")
        if "pages_fetched" not in log_cols:
            cursor.execute("ALTER TABLE sync_logs ADD COLUMN pages_fetched INTEGER DEFAULT 1")


def _migration_005_production_indexes(conn: sqlite3.Connection):
    """Adds composite query indexes for fast Explore pagination, expiration checks, and analytics."""
    cursor = conn.cursor()
    if _get_table_columns(cursor, "opportunities"):
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_active_posted ON opportunities(is_active, posted_at DESC, id DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_opp_active_deadline ON opportunities(is_active, deadline, id DESC)")
    if _get_table_columns(cursor, "applications"):
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_apps_user_created ON applications(user_id, created_at DESC)")


MIGRATIONS = [
    (1, "001_discovery_and_applications", _migration_001_discovery_and_applications),
    (2, "002_add_jobicy_himalayas_update_themuse", _migration_002_add_jobicy_himalayas),
    (3, "003_security_rbac_and_isolation", _migration_003_security_rbac_and_isolation),
    (4, "004_phase3_aggregation_quality", _migration_004_phase3_aggregation_quality),
    (5, "005_production_indexes", _migration_005_production_indexes),
]


def run_migrations(conn: sqlite3.Connection):
    """Applies all unapplied forward-only SQLite schema migrations."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("SELECT version FROM schema_migrations")
    applied = {row[0] for row in cursor.fetchall()}

    for version, name, fn in MIGRATIONS:
        if version not in applied:
            fn(conn)
            cursor.execute(
                "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                (version, name),
            )
    conn.commit()
