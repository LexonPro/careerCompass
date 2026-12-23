from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import sqlite3

import migrations

DB_PATH = os.environ.get("CAREER_COMPASS_DB", os.path.join(os.path.dirname(__file__), "career_compass.db"))

APPLICATION_STATUSES = (
    "Saved",
    "Preparing Application",
    "Applied",
    "Online Assessment",
    "Interview Scheduled",
    "Interview Completed",
    "Offer Received",
    "Rejected",
    "Withdrawn",
)

EMPLOYMENT_TYPES = (
    "Internship",
    "Full-time",
    "Part-time",
    "Contract",
    "Freelance",
    "Apprenticeship",
    "Fellowship",
    "Graduate Program",
    "Unknown",
)

WORK_MODES = ("Remote", "Hybrid", "On-site", "Not specified")

INDIA_CITY_ALIASES = [
    "india", "bengaluru", "bangalore", "hyderabad", "pune", "mumbai", "chennai",
    "delhi", "new delhi", "ncr", "noida", "greater noida", "gurugram", "gurgaon",
    "kolkata", "ahmedabad", "jaipur", "chandigarh", "kochi", "indore", "bhubaneswar",
]

DELHI_NCR_ALIASES = [
    "delhi ncr", "delhi", "new delhi", "noida", "greater noida", "gurugram", "gurgaon",
    "faridabad", "ghaziabad",
]


def get_db():
    db_path = os.environ.get("CAREER_COMPASS_DB", DB_PATH)
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA temp_store = MEMORY")
    return conn


def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # Table for storing user resume analysis scans
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS scans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_name TEXT DEFAULT 'Student User',
        target_role TEXT NOT NULL,
        ats_score REAL NOT NULL,
        readiness_score REAL NOT NULL,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        details_json TEXT NOT NULL
    )
    """)

    # Table for role benchmarks and skill taxonomies
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS skills_taxonomy (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role_name TEXT UNIQUE NOT NULL,
        description TEXT NOT NULL,
        core_skills TEXT NOT NULL,
        optional_skills TEXT NOT NULL,
        recommended_projects TEXT NOT NULL,
        learning_roadmap TEXT NOT NULL
    )
    """)

    # Pre-seed industry standard roles if table is empty
    cursor.execute("SELECT COUNT(*) FROM skills_taxonomy")
    if cursor.fetchone()[0] == 0:
        preseeded_roles = [
            {
                "role_name": "Data Engineer",
                "description": "Designs, builds, and maintains data pipelines, data warehouses, and ETL processes for enterprise analytics.",
                "core_skills": ["python", "sql", "spark", "hadoop", "etl", "data warehouse", "snowflake", "airflow", "postgresql", "kafka"],
                "optional_skills": ["aws", "docker", "dbt", "pyspark", "bigquery", "redshift", "kubernetes"],
                "recommended_projects": [
                    "Real-time Streaming Data Pipeline using Apache Kafka & Spark",
                    "Automated ETL Workflow with Apache Airflow & PostgreSQL",
                    "Cloud Data Lakehouse Implementation on AWS S3 & Snowflake"
                ],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Advanced SQL & Database Modeling", "details": "Master indexing, partitioning, window functions, and dimensional modeling (Star & Snowflake schemas)."},
                    {"week": "Weeks 3-4", "title": "Python & Data Processing Engine", "details": "Build custom ETL scripts using PySpark, pandas, and SQLAlchemy."},
                    {"week": "Weeks 5-6", "title": "Orchestration & Data Warehousing", "details": "Learn Apache Airflow DAGs, dbt models, and Snowflake data pipelines."},
                    {"week": "Weeks 7-8", "title": "Streaming & Cloud Deployment", "details": "Implement Apache Kafka message streaming and deploy pipelines via Docker on AWS/GCP."}
                ]
            },
            {
                "role_name": "Full Stack Developer",
                "description": "Develops responsive frontend user interfaces and robust backend server APIs.",
                "core_skills": ["javascript", "react", "node.js", "html5", "css3", "express", "mongodb", "postgresql", "rest api", "git"],
                "optional_skills": ["typescript", "next.js", "docker", "graphql", "tailwind", "redux", "aws"],
                "recommended_projects": [
                    "Full-Stack Collaborative Workspace App (React + Node + Socket.io)",
                    "E-Commerce SaaS Platform with Stripe Payment Integration",
                    "RESTful Microservices Architecture with JWT Authentication"
                ],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Modern Frontend Core", "details": "Master HTML5, CSS Grid/Flexbox, ES6+ JavaScript, and state management in React."},
                    {"week": "Weeks 3-4", "title": "Backend API Development", "details": "Build RESTful APIs with Node.js/Express or Python Flask/FastAPI with JWT authentication."},
                    {"week": "Weeks 5-6", "title": "Databases & ORM", "details": "Integrate PostgreSQL (SQL) and MongoDB (NoSQL) with Prisma or Mongoose."},
                    {"week": "Weeks 7-8", "title": "Deployment & DevOps Basics", "details": "Containerize apps with Docker and deploy to Vercel/Render with CI/CD GitHub Actions."}
                ]
            },
            {
                "role_name": "Software Development Engineer (SDE)",
                "description": "Focuses on data structures, system design, algorithm optimization, and object-oriented software engineering.",
                "core_skills": ["java", "python", "c++", "data structures", "algorithms", "system design", "object oriented programming", "sql", "git", "unit testing"],
                "optional_skills": ["spring boot", "microservices", "docker", "redis", "kafka", "multithreading"],
                "recommended_projects": [
                    "Distributed Key-Value Store with Raft Consensus",
                    "High-Throughput URL Shortener with Redis Caching",
                    "Multithreaded In-Memory Task Scheduler"
                ],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Core Data Structures & Algorithms", "details": "Solve 100+ LeetCode problems covering Trees, Graphs, Dynamic Programming, and Two Pointers."},
                    {"week": "Weeks 3-4", "title": "Object-Oriented Design & Clean Code", "details": "Apply Design Patterns (Factory, Strategy, Observer) and SOLID principles in Java/C++."},
                    {"week": "Weeks 5-6", "title": "System Design Fundamentals", "details": "Understand Load Balancing, Caching, Database Sharding, and Message Queues."},
                    {"week": "Weeks 7-8", "title": "Production Engineering", "details": "Implement unit testing (JUnit/pytest), CI/CD pipelines, and git branching workflow."}
                ]
            },
            {
                "role_name": "Data Scientist",
                "description": "Extracts actionable insights from unstructured data using machine learning algorithms, statistics, and visualization.",
                "core_skills": ["python", "machine learning", "pandas", "numpy", "scikit-learn", "sql", "statistics", "data visualization", "matplotlib", "seaborn"],
                "optional_skills": ["tensorflow", "pytorch", "deep learning", "nlp", "tableau", "power bi", "bigquery"],
                "recommended_projects": [
                    "Predictive Customer Churn Analytics Platform",
                    "Exploratory Financial Market Data & Time Series Forecasting",
                    "Automated NLP Sentiment Analyzer for Customer Reviews"
                ],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Applied Statistics & Exploratory Data Analysis", "details": "Master Descriptive/Inferential Statistics, Hypothesis Testing, pandas, and seaborn."},
                    {"week": "Weeks 3-4", "title": "Supervised Machine Learning", "details": "Implement Regression, Decision Trees, Random Forests, XGBoost, and evaluation metrics."},
                    {"week": "Weeks 5-6", "title": "Unsupervised Learning & Feature Engineering", "details": "Master K-Means clustering, PCA dimension reduction, and feature scaling pipelines."},
                    {"week": "Weeks 7-8", "title": "Model Deployment", "details": "Serve ML models via Flask/FastAPI REST API endpoints or Streamlit dashboards."}
                ]
            },
            {
                "role_name": "AI/ML Engineer",
                "description": "Builds and deploys scalable Deep Learning models, Natural Language Processing pipelines, and Generative AI applications.",
                "core_skills": ["python", "pytorch", "tensorflow", "deep learning", "nlp", "transformers", "hugging face", "scikit-learn", "computer vision", "opencv"],
                "optional_skills": ["langchain", "vector databases", "faiss", "llm fine-tuning", "onnx", "docker", "cuda"],
                "recommended_projects": [
                    "RAG-based Document Search Assistant using LangChain & Pinecone",
                    "Fine-Tuned LLaMA/Mistral Model for Domain-Specific Q&A",
                    "Real-Time Object Detection & Tracking System with YOLO & PyTorch"
                ],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Deep Learning Fundamentals", "details": "Master Neural Networks, Backpropagation, CNNs, and PyTorch tensor operations."},
                    {"week": "Weeks 3-4", "title": "NLP & Transformers Architecture", "details": "Understand Self-Attention, BERT, GPT models, and Hugging Face pipelines."},
                    {"week": "Weeks 5-6", "title": "Generative AI & LLMs", "details": "Build Retrieval-Augmented Generation (RAG) applications using Vector DBs (Chroma/Pinecone)."},
                    {"week": "Weeks 7-8", "title": "MLOps & Model Serving", "details": "Quantize models, optimize inference with ONNX, and deploy via FastAPI on cloud GPU."}
                ]
            },
            {
                "role_name": "DevOps Engineer",
                "description": "Automates infrastructure, continuous integration, continuous delivery (CI/CD), cloud operations, and monitoring.",
                "core_skills": ["linux", "docker", "kubernetes", "git", "ci/cd", "github actions", "bash", "terraform", "aws", "ansible"],
                "optional_skills": ["prometheus", "grafana", "python", "helm", "argo cd", "gcp", "azure"],
                "recommended_projects": [
                    "Automated Multi-Stage CI/CD Pipeline with GitHub Actions & Docker Hub",
                    "Infrastructure as Code (IaC) Provisioning AWS VPC with Terraform",
                    "Kubernetes Cluster Monitoring Setup with Prometheus & Grafana"
                ],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Linux Administration & Scripting", "details": "Master Bash scripting, process management, networking, and SSH keys."},
                    {"week": "Weeks 3-4", "title": "Containerization with Docker", "details": "Write multi-stage Dockerfiles, Docker Compose, and networking."},
                    {"week": "Weeks 5-6", "title": "CI/CD & Infrastructure as Code", "details": "Automate testing & deployment with GitHub Actions/Jenkins and Terraform scripts."},
                    {"week": "Weeks 7-8", "title": "Kubernetes & Monitoring", "details": "Deploy microservices on K8s clusters and configure Prometheus metrics & Grafana alerts."}
                ]
            }
        ]

        for r in preseeded_roles:
            cursor.execute("""
            INSERT INTO skills_taxonomy (role_name, description, core_skills, optional_skills, recommended_projects, learning_roadmap)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (
                r["role_name"],
                r["description"],
                json.dumps(r["core_skills"]),
                json.dumps(r["optional_skills"]),
                json.dumps(r["recommended_projects"]),
                json.dumps(r["learning_roadmap"])
            ))

    conn.commit()
    migrations.run_migrations(conn)
    try:
        db_path = os.environ.get("CAREER_COMPASS_DB", DB_PATH)
        if db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
    except Exception:
        pass
    conn.close()
    try:
        db_path = os.environ.get("CAREER_COMPASS_DB", DB_PATH)
        if os.path.exists(db_path):
            os.chmod(db_path, 0o600)
    except Exception:
        pass


# ==========================================
# USER & PROFILE DATA ACCESS
# ==========================================

def create_user(email: str, full_name: str, password_hash: str, role: str = "user") -> int:
    safe_role = role if role in ("user", "admin") else "user"
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO users (email, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
        (email.strip().lower(), full_name.strip(), password_hash, safe_role),
    )
    user_id = cursor.lastrowid
    cursor.execute("INSERT INTO user_profiles (user_id) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()
    return user_id


def set_user_role(user_id: int, role: str) -> bool:
    if role not in ("user", "admin"):
        raise ValueError("Invalid role")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET role = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (role, user_id))
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated


def get_user_by_email(email: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, email, full_name, role, is_active, created_at FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_profile(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        cursor.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (user_id,))
        conn.commit()
        cursor.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    prof = dict(row)
    for field in (
        "preferred_domains",
        "preferred_roles",
        "preferred_locations",
        "preferred_work_modes",
        "preferred_employment_types",
        "resume_skills",
    ):
        try:
            prof[field] = json.loads(prof.get(field) or "[]")
        except Exception:
            prof[field] = []
    return prof


def update_user_profile(user_id: int, data: dict):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (user_id,))

    json_fields = (
        "preferred_domains",
        "preferred_roles",
        "preferred_locations",
        "preferred_work_modes",
        "preferred_employment_types",
        "resume_skills",
    )
    set_clauses = []
    params = []
    for f in json_fields:
        if f in data:
            val = data[f] if isinstance(data[f], list) else []
            cleaned = list(dict.fromkeys(str(x).strip() for x in val if str(x).strip()))
            set_clauses.append(f"{f} = ?")
            params.append(json.dumps(cleaned))

    if "graduation_year" in data:
        set_clauses.append("graduation_year = ?")
        params.append(data["graduation_year"])
    if "experience_years" in data:
        set_clauses.append("experience_years = ?")
        params.append(data["experience_years"])
    if "experience_level" in data:
        set_clauses.append("experience_level = ?")
        params.append(data["experience_level"])

    if "full_name" in data and isinstance(data["full_name"], str) and data["full_name"].strip():
        cursor.execute(
            "UPDATE users SET full_name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (data["full_name"].strip(), user_id),
        )

    if set_clauses:
        set_clauses.append("updated_at = CURRENT_TIMESTAMP")
        sql = f"UPDATE user_profiles SET {', '.join(set_clauses)} WHERE user_id = ?"
        params.append(user_id)
        cursor.execute(sql, params)

    conn.commit()
    conn.close()
    return get_user_profile(user_id)


def sync_resume_skills_to_profile(user_id: int, skills: list, target_role: str = None):
    """Merges newly parsed resume skills and target role into the user's recommendation profile."""
    if not user_id:
        return
    prof = get_user_profile(user_id)
    if not prof:
        return
    existing_skills = prof.get("resume_skills") or []
    merged_skills = sorted(set(existing_skills).union(set(skills or [])))
    roles = prof.get("preferred_roles") or []
    if target_role and target_role not in roles:
        roles = [target_role] + roles
    update_user_profile(user_id, {"resume_skills": merged_skills, "preferred_roles": roles[:5]})


# ==========================================
# RESUME SCANS & ROLE TAXONOMY
# ==========================================

def _hash_guest_token(session_token: str | None) -> str | None:
    """Normalizes and hashes an opaque session guest token before DB storage or lookup."""
    if not isinstance(session_token, str):
        return None
    cleaned = session_token.strip()
    if len(cleaned) < 16:
        return None
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def save_scan(user_name, target_role, ats_score, readiness_score, details, user_id=None, session_token=None):
    token_hash = None if user_id is not None else _hash_guest_token(session_token)
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO scans (user_name, target_role, ats_score, readiness_score, details_json, user_id, session_token)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (user_name, target_role, ats_score, readiness_score, json.dumps(details), user_id, token_hash))
    conn.commit()
    scan_id = cursor.lastrowid
    conn.close()
    return scan_id


def claim_guest_scans(session_token: str, user_id: int):
    """Attaches scans created earlier in the same anonymous browser session to the logged-in user and clears guest token."""
    token_hash = _hash_guest_token(session_token)
    if not token_hash or not user_id:
        return
    conn = get_db()
    conn.execute(
        "UPDATE scans SET user_id = ?, session_token = NULL WHERE user_id IS NULL AND session_token = ?",
        (user_id, token_hash),
    )
    conn.commit()
    conn.close()


def get_recent_scans(limit=10, user_id=None, session_token=None):
    conn = get_db()
    cursor = conn.cursor()
    if user_id is not None:
        cursor.execute(
            "SELECT id, user_name, target_role, ats_score, readiness_score, timestamp, details_json "
            "FROM scans WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
    else:
        token_hash = _hash_guest_token(session_token)
        if not token_hash:
            conn.close()
            return []
        cursor.execute(
            "SELECT id, user_name, target_role, ats_score, readiness_score, timestamp, details_json "
            "FROM scans WHERE user_id IS NULL AND session_token = ? ORDER BY id DESC LIMIT ?",
            (token_hash, limit),
        )
    rows = cursor.fetchall()
    conn.close()
    scans = []
    for r in rows:
        item = {
            "id": r["id"],
            "user_name": r["user_name"],
            "target_role": r["target_role"],
            "ats_score": r["ats_score"],
            "readiness_score": r["readiness_score"],
            "timestamp": r["timestamp"],
        }
        try:
            details = json.loads(r["details_json"]) if r["details_json"] else {}
            item["filename"] = details.get("filename", "")
            item["has_full_report"] = isinstance(details.get("analysis_result"), dict)
        except Exception:
            item["filename"] = ""
            item["has_full_report"] = False
        scans.append(item)
    return scans


def get_scan_by_id(scan_id: int, user_id=None, session_token=None):
    conn = get_db()
    cursor = conn.cursor()
    if user_id is not None:
        cursor.execute(
            "SELECT id, user_name, target_role, ats_score, readiness_score, timestamp, details_json "
            "FROM scans WHERE id = ? AND user_id = ?",
            (scan_id, user_id),
        )
    else:
        token_hash = _hash_guest_token(session_token)
        if not token_hash:
            conn.close()
            return None
        cursor.execute(
            "SELECT id, user_name, target_role, ats_score, readiness_score, timestamp, details_json "
            "FROM scans WHERE id = ? AND user_id IS NULL AND session_token = ?",
            (scan_id, token_hash),
        )
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    res = dict(row)
    try:
        res["details"] = json.loads(res["details_json"]) if res["details_json"] else {}
    except Exception:
        res["details"] = {}
    return res


def delete_scan(scan_id: int, user_id=None, session_token=None) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    if user_id is not None:
        cursor.execute("DELETE FROM scans WHERE id = ? AND user_id = ?", (scan_id, user_id))
    else:
        token_hash = _hash_guest_token(session_token)
        if not token_hash:
            conn.close()
            return False
        cursor.execute("DELETE FROM scans WHERE id = ? AND user_id IS NULL AND session_token = ?", (scan_id, token_hash))
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def get_role_taxonomy(role_name):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM skills_taxonomy WHERE role_name = ?", (role_name,))
    row = cursor.fetchone()
    conn.close()
    if row:
        res = dict(row)
        res["core_skills"] = json.loads(res["core_skills"])
        res["optional_skills"] = json.loads(res["optional_skills"])
        res["recommended_projects"] = json.loads(res["recommended_projects"])
        res["learning_roadmap"] = json.loads(res["learning_roadmap"])
        return res
    return None


def get_all_roles():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT role_name, description, core_skills FROM skills_taxonomy ORDER BY role_name ASC")
    rows = cursor.fetchall()
    conn.close()
    results = []
    for r in rows:
        item = {"role_name": r["role_name"], "description": r["description"]}
        try:
            item["core_skills"] = json.loads(r["core_skills"])
        except Exception:
            item["core_skills"] = []
        results.append(item)
    return results


# ==========================================
# DISCOVERY OPPORTUNITIES & SOURCES (STAGES 1-5, 10)
# ==========================================

def escape_like(query: str) -> str:
    """Escapes backslash, percent, and underscore characters for SQL LIKE with ESCAPE '\\'."""
    return query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _row_to_opportunity_dict(row) -> dict:
    d = dict(row)
    for jf in ("required_skills", "also_seen_on", "graduation_years"):
        try:
            d[jf] = json.loads(d.get(jf) or "[]")
        except Exception:
            d[jf] = []
    d["is_active"] = bool(d.get("is_active", 1))
    if not d.get("lifecycle_status"):
        verif = (d.get("verification_status") or "").lower()
        if not d["is_active"] and verif == "closed":
            d["lifecycle_status"] = "closed"
        elif not d["is_active"] or verif == "expired":
            d["lifecycle_status"] = "expired"
        elif verif in ("stale", "unverified"):
            d["lifecycle_status"] = "unverified"
        elif verif == "failed_verification":
            d["lifecycle_status"] = "failed_verification"
        else:
            d["lifecycle_status"] = "active"
    return d


def _build_location_clause(loc_values: list, params: list) -> str:
    or_parts = []
    for loc in loc_values:
        loc_clean = loc.strip().lower()
        if not loc_clean:
            continue
        if loc_clean == "remote":
            or_parts.append("(LOWER(work_mode) = 'remote' OR LOWER(location) LIKE ? ESCAPE '\\')")
            params.append("%remote%")
        elif loc_clean == "india":
            sub = ["LOWER(location_country) = 'india'"]
            for alias in INDIA_CITY_ALIASES:
                sub.append("LOWER(location) LIKE ? ESCAPE '\\'")
                params.append(f"%{escape_like(alias)}%")
            or_parts.append(f"({' OR '.join(sub)})")
        elif loc_clean in ("delhi ncr", "delhi"):
            sub = []
            for alias in DELHI_NCR_ALIASES:
                sub.append("LOWER(location) LIKE ? ESCAPE '\\'")
                params.append(f"%{escape_like(alias)}%")
            or_parts.append(f"({' OR '.join(sub)})")
        elif loc_clean == "bengaluru":
            or_parts.append("(LOWER(location) LIKE ? ESCAPE '\\' OR LOWER(location) LIKE ? ESCAPE '\\')")
            params.extend(["%bengaluru%", "%bangalore%"])
        elif loc_clean == "gurugram":
            or_parts.append("(LOWER(location) LIKE ? ESCAPE '\\' OR LOWER(location) LIKE ? ESCAPE '\\')")
            params.extend(["%gurugram%", "%gurgaon%"])
        elif loc_clean == "other cities":
            known = INDIA_CITY_ALIASES + ["remote", "not specified"]
            neg = []
            for k in known:
                neg.append("LOWER(location) NOT LIKE ? ESCAPE '\\'")
                params.append(f"%{escape_like(k)}%")
            or_parts.append(f"({' AND '.join(neg)})")
        else:
            escaped = escape_like(loc_clean)
            or_parts.append("(LOWER(location) LIKE ? ESCAPE '\\' OR LOWER(location_country) LIKE ? ESCAPE '\\')")
            params.extend([f"%{escaped}%", f"%{escaped}%"])
    return f"({' OR '.join(or_parts)})" if or_parts else ""


def _build_compensation_clause(brackets: list, params: list) -> str:
    or_parts = []
    for b in brackets:
        val = b.strip().lower()
        if val == "unpaid":
            or_parts.append("compensation_period = 'unpaid'")
        elif val == "not_disclosed":
            or_parts.append("(compensation_period = 'unknown' AND stipend_min IS NULL AND stipend_max IS NULL AND salary_min IS NULL AND salary_max IS NULL)")
        elif val == "below_10000":
            or_parts.append("((stipend_min IS NOT NULL AND stipend_min > 0 AND stipend_min < 10000) OR (stipend_max IS NOT NULL AND stipend_max > 0 AND stipend_max < 10000))")
        elif val == "10000_20000":
            or_parts.append("(COALESCE(stipend_max, stipend_min) >= 10000 AND COALESCE(stipend_min, stipend_max) <= 20000)")
        elif val == "20000_40000":
            or_parts.append("(COALESCE(stipend_max, stipend_min) >= 20000 AND COALESCE(stipend_min, stipend_max) <= 40000)")
        elif val == "40000_60000":
            or_parts.append("(COALESCE(stipend_max, stipend_min) >= 40000 AND COALESCE(stipend_min, stipend_max) <= 60000)")
        elif val == "above_60000":
            or_parts.append("(COALESCE(stipend_max, stipend_min) >= 60000 OR COALESCE(salary_max, salary_min) >= 720000)")
    return f"({' OR '.join(or_parts)})" if or_parts else ""


def query_opportunities(filters: dict) -> dict:
    """Server-side multi-select filtering, sorting, and pagination over discovered opportunities."""
    conn = get_db()
    cursor = conn.cursor()

    where_clauses = []
    params = []

    if not filters.get("include_inactive"):
        where_clauses.append("is_active = 1")

    # Search across title, company, skills, domain, location, description
    search = (filters.get("search") or "").strip()
    if search:
        tokens = [t for t in search.split() if t]
        for tok in tokens:
            esc = escape_like(tok.lower())
            pat = f"%{esc}%"
            where_clauses.append(
                "(LOWER(title) LIKE ? ESCAPE '\\' OR LOWER(company_name) LIKE ? ESCAPE '\\' "
                "OR LOWER(required_skills) LIKE ? ESCAPE '\\' OR LOWER(domain) LIKE ? ESCAPE '\\' "
                "OR LOWER(location) LIKE ? ESCAPE '\\' OR LOWER(description) LIKE ? ESCAPE '\\')"
            )
            params.extend([pat, pat, pat, pat, pat, pat])

    # Multi-select OR within category, AND between categories
    emp_types = filters.get("employment_type") or []
    if emp_types:
        placeholders = ", ".join(["?"] * len(emp_types))
        where_clauses.append(f"employment_type IN ({placeholders})")
        params.extend(emp_types)

    work_modes = filters.get("work_mode") or []
    if work_modes:
        placeholders = ", ".join(["?"] * len(work_modes))
        where_clauses.append(f"work_mode IN ({placeholders})")
        params.extend(work_modes)

    domains = filters.get("domain") or []
    if domains:
        placeholders = ", ".join(["?"] * len(domains))
        where_clauses.append(f"domain IN ({placeholders})")
        params.extend(domains)

    experiences = filters.get("experience") or []
    if experiences:
        placeholders = ", ".join(["?"] * len(experiences))
        where_clauses.append(f"experience_required IN ({placeholders})")
        params.extend(experiences)

    locations = filters.get("location") or []
    if locations:
        loc_sql = _build_location_clause(locations, params)
        if loc_sql:
            where_clauses.append(loc_sql)

    sources = filters.get("source") or []
    if sources:
        source_ors = []
        for s in sources:
            source_ors.append("source_id = ?")
            params.append(s)
            source_ors.append("also_seen_on LIKE ? ESCAPE '\\'")
            params.append(f'%"{escape_like(s)}"%')
        where_clauses.append(f"({' OR '.join(source_ors)})")

    # Compensation brackets + numeric stipend bounds
    brackets = filters.get("stipend_bracket") or []
    if brackets:
        comp_sql = _build_compensation_clause(brackets, params)
        if comp_sql:
            where_clauses.append(comp_sql)

    stipend_min = filters.get("stipend_min")
    if stipend_min is not None:
        where_clauses.append("COALESCE(stipend_max, stipend_min) >= ?")
        params.append(stipend_min)

    stipend_max = filters.get("stipend_max")
    if stipend_max is not None:
        where_clauses.append("COALESCE(stipend_min, stipend_max) <= ?")
        params.append(stipend_max)

    # Posted date filter (actual posted_at only — unknown posted_at excluded when window chosen)
    posted_after = (filters.get("posted_after") or "").strip().lower()
    if posted_after and posted_after != "any":
        now = datetime.now(timezone.utc)
        cutoff = None
        if posted_after == "24h":
            cutoff = now - timedelta(hours=24)
        elif posted_after == "3d":
            cutoff = now - timedelta(days=3)
        elif posted_after == "7d":
            cutoff = now - timedelta(days=7)
        elif posted_after == "15d":
            cutoff = now - timedelta(days=15)
        elif posted_after == "30d":
            cutoff = now - timedelta(days=30)
        else:
            # Explicit YYYY-MM-DD
            cutoff_str = posted_after[:10]
            where_clauses.append("posted_at IS NOT NULL AND substr(posted_at, 1, 10) >= ?")
            params.append(cutoff_str)
            cutoff = None
        if cutoff is not None:
            where_clauses.append("posted_at IS NOT NULL AND posted_at >= ?")
            params.append(cutoff.strftime("%Y-%m-%dT%H:%M:%SZ"))

    # Deadline filter
    deadline_before = (filters.get("deadline_before") or "").strip().lower()
    if deadline_before:
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if deadline_before == "none":
            where_clauses.append("(deadline IS NULL OR deadline = '')")
        elif deadline_before == "today":
            where_clauses.append("deadline = ?")
            params.append(today_str)
        elif deadline_before in ("3d", "7d", "15d"):
            days = int(deadline_before[:-1])
            end_str = (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")
            where_clauses.append("deadline IS NOT NULL AND deadline >= ? AND deadline <= ?")
            params.extend([today_str, end_str])
        else:
            where_clauses.append("deadline IS NOT NULL AND deadline <= ?")
            params.append(deadline_before[:10])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    # Sorting (real data fields only — never fake relevance)
    sort = (filters.get("sort") or "latest").strip().lower()
    if sort == "oldest":
        order_sql = "ORDER BY CASE WHEN posted_at IS NULL THEN 1 ELSE 0 END, posted_at ASC, id ASC"
    elif sort == "deadline":
        order_sql = "ORDER BY CASE WHEN deadline IS NULL OR deadline = '' THEN 1 ELSE 0 END, deadline ASC, id DESC"
    elif sort == "highest_stipend":
        order_sql = "ORDER BY COALESCE(stipend_max, stipend_min, CASE WHEN salary_max IS NOT NULL THEN salary_max / 12 ELSE NULL END, -1) DESC, id DESC"
    elif sort == "relevant" and search:
        tokens = [t.lower() for t in search.split() if t]
        score_exprs = []
        order_params = []
        for tok in tokens[:5]:
            pat_tok = f"%{escape_like(tok)}%"
            score_exprs.append(
                "(CASE WHEN LOWER(title) LIKE ? ESCAPE '\\' THEN 3 ELSE 0 END + "
                "CASE WHEN LOWER(required_skills) LIKE ? ESCAPE '\\' THEN 2 ELSE 0 END + "
                "CASE WHEN LOWER(company_name) LIKE ? ESCAPE '\\' THEN 1 ELSE 0 END)"
            )
            order_params.extend([pat_tok, pat_tok, pat_tok])
        score_sql = " + ".join(score_exprs) if score_exprs else "0"
        order_sql = f"ORDER BY ({score_sql}) DESC, CASE WHEN posted_at IS NULL THEN 1 ELSE 0 END, posted_at DESC, id DESC"
    else:  # latest (default) — matches idx_opp_active_posted without temp B-tree sort
        order_sql = "ORDER BY posted_at DESC, id DESC"
        order_params = []

    if sort != "relevant" or not search:
        order_params = []

    page = max(int(filters.get("page") or 1), 1)
    page_size = min(max(int(filters.get("page_size") or 20), 1), 100)
    offset = (page - 1) * page_size

    count_sql = f"SELECT COUNT(*) FROM opportunities {where_sql}"
    cursor.execute(count_sql, params)
    total = cursor.fetchone()[0]

    data_sql = f"SELECT * FROM opportunities {where_sql} {order_sql} LIMIT ? OFFSET ?"
    cursor.execute(data_sql, params + order_params + [page_size, offset])
    rows = cursor.fetchall()
    conn.close()

    total_pages = max((total + page_size - 1) // page_size, 1)
    return {
        "opportunities": [_row_to_opportunity_dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def query_recommendation_candidates(profile: dict = None, batch_size: int = 250, max_scan: int = 3000) -> list[dict]:
    """
    Retrieves eligible active opportunity candidates from SQLite via paginated batches
    and SQL pre-filtering without dropping older high-relevance records or unknown fields.
    """
    profile = profile or {}
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    where_clauses = [
        "is_active = 1",
        "(deadline IS NULL OR deadline = '' OR deadline >= ?)",
    ]
    params = [today_str]

    pref_emps = [str(e).strip() for e in (profile.get("preferred_employment_types") or []) if str(e).strip()]
    if pref_emps:
        ph = ", ".join(["?"] * len(pref_emps))
        where_clauses.append(f"(employment_type IN ({ph}) OR employment_type = 'Unknown')")
        params.extend(pref_emps)

    pref_modes = [str(m).strip() for m in (profile.get("preferred_work_modes") or []) if str(m).strip()]
    if pref_modes:
        ph = ", ".join(["?"] * len(pref_modes))
        where_clauses.append(f"(work_mode IN ({ph}) OR work_mode = 'Not specified')")
        params.extend(pref_modes)

    where_sql = " AND ".join(where_clauses)
    order_sql = "ORDER BY posted_at DESC, id DESC"

    conn = get_db()
    cursor = conn.cursor()
    candidates = []
    offset = 0
    safe_batch = max(min(int(batch_size or 250), 500), 50)
    safe_cap = max(int(max_scan or 3000), safe_batch)

    while offset < safe_cap:
        fetch_n = min(safe_batch, safe_cap - offset)
        cursor.execute(
            f"SELECT * FROM opportunities WHERE {where_sql} {order_sql} LIMIT ? OFFSET ?",
            params + [fetch_n, offset],
        )
        rows = cursor.fetchall()
        if not rows:
            break
        candidates.extend(_row_to_opportunity_dict(r) for r in rows)
        if len(rows) < fetch_n:
            break
        offset += len(rows)

    conn.close()
    return candidates


def get_discovered_opportunity_by_id(opp_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,))
    row = cursor.fetchone()
    conn.close()
    return _row_to_opportunity_dict(row) if row else None


def get_opportunity_sources(include_sensitive: bool = False):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.*,
               (SELECT COUNT(*) FROM opportunities o WHERE o.source_id = s.id AND o.is_active = 1) AS active_count
        FROM opportunity_sources s
        ORDER BY
            CASE s.integration_mode
                WHEN 'api_integrated' THEN 0
                WHEN 'rss_integrated' THEN 1
                WHEN 'configurable_api' THEN 2
                ELSE 3
            END,
            s.name ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    sources = []
    for r in rows:
        item = dict(r)
        if include_sensitive:
            try:
                item["requires_env_vars"] = json.loads(item.get("requires_env_vars") or "[]")
            except Exception:
                item["requires_env_vars"] = []
        else:
            item["requires_env_vars"] = []
            item["last_error"] = None
        item["is_enabled"] = bool(item.get("is_enabled", 1))
        sources.append(item)
    return sources


def get_sync_status(include_sensitive: bool = False):
    sources = get_opportunity_sources(include_sensitive=include_sensitive)
    conn = get_db()
    cursor = conn.cursor()
    logs = []
    if include_sensitive:
        cursor.execute("""
            SELECT l.*, s.name AS source_name
            FROM sync_logs l
            LEFT JOIN opportunity_sources s ON l.source_id = s.id
            ORDER BY l.id DESC
            LIMIT 30
        """)
        logs = [dict(r) for r in cursor.fetchall()]
    cursor.execute("SELECT COUNT(*) FROM opportunities WHERE is_active = 1")
    active_total = cursor.fetchone()[0]
    lifecycle_counts = {st: 0 for st in ("active", "expired", "closed", "unverified", "failed_verification")}
    try:
        for row in cursor.execute("SELECT lifecycle_status, COUNT(*) AS cnt FROM opportunities GROUP BY lifecycle_status").fetchall():
            st_key = (row["lifecycle_status"] or "active").lower()
            lifecycle_counts[st_key] = lifecycle_counts.get(st_key, 0) + row["cnt"]
    except Exception:
        pass
    conn.close()
    return {
        "active_opportunities": active_total,
        "lifecycle_counts": lifecycle_counts,
        "sources": sources,
        "recent_logs": logs,
    }


def get_audit_logs(limit: int = 50):
    safe_limit = min(max(int(limit or 50), 1), 200)
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_id, action, target_type, target_id, ip_address, details, created_at FROM audit_logs ORDER BY id DESC LIMIT ?", (safe_limit,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def report_opportunity(opp_id: int, user_id, reason: str, details: str = "") -> int:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO opportunity_reports (opportunity_id, user_id, reason, details) VALUES (?, ?, ?, ?)",
        (opp_id, user_id, reason.strip(), (details or "").strip() or None),
    )
    conn.commit()
    report_id = cursor.lastrowid
    conn.close()
    return report_id


# ==========================================
# USER APPLICATIONS & STATUS HISTORY (STAGE 6 & 7)
# ==========================================

def create_application(user_id: int, data: dict) -> int:
    conn = get_db()
    cursor = conn.cursor()
    status = data.get("current_status") or "Saved"
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    saved_date = data.get("saved_date") or today_str
    applied_date = data.get("applied_date") or (today_str if status == "Applied" else None)

    cursor.execute("""
        INSERT INTO applications (
            user_id, opportunity_id, company, position, original_platform,
            employment_type, work_mode, location, application_url, original_listing_url,
            current_status, saved_date, applied_date, deadline, assessment_date,
            interview_date, follow_up_date, notes, recruiter_name, recruiter_email,
            recruiter_notes, offer_details
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        data.get("opportunity_id"),
        data["company"].strip(),
        data["position"].strip(),
        (data.get("original_platform") or "Direct").strip(),
        data.get("employment_type") or "Unknown",
        data.get("work_mode") or "Not specified",
        (data.get("location") or "").strip(),
        data.get("application_url") or None,
        data.get("original_listing_url") or None,
        status,
        saved_date,
        applied_date,
        data.get("deadline") or None,
        data.get("assessment_date") or None,
        data.get("interview_date") or None,
        data.get("follow_up_date") or None,
        data.get("notes") or None,
        data.get("recruiter_name") or None,
        data.get("recruiter_email") or None,
        data.get("recruiter_notes") or None,
        data.get("offer_details") or None,
    ))
    app_id = cursor.lastrowid
    cursor.execute("""
        INSERT INTO application_status_history (application_id, user_id, previous_status, new_status, note)
        VALUES (?, ?, NULL, ?, ?)
    """, (app_id, user_id, status, data.get("status_note") or "Application tracked"))
    conn.commit()
    conn.close()
    return app_id


def get_applications(user_id: int, filters: dict = None) -> list:
    filters = filters or {}
    conn = get_db()
    cursor = conn.cursor()

    query = "SELECT * FROM applications WHERE user_id = ?"
    params = [user_id]

    status = filters.get("status")
    if status and status != "All":
        query += " AND current_status = ?"
        params.append(status)

    emp = filters.get("employment_type")
    if emp and emp != "All":
        query += " AND employment_type = ?"
        params.append(emp)

    mode = filters.get("work_mode")
    if mode and mode != "All":
        query += " AND work_mode = ?"
        params.append(mode)

    search = (filters.get("search") or "").strip()
    if search:
        esc = escape_like(search.lower())
        pat = f"%{esc}%"
        query += " AND (LOWER(position) LIKE ? ESCAPE '\\' OR LOWER(company) LIKE ? ESCAPE '\\' OR LOWER(original_platform) LIKE ? ESCAPE '\\')"
        params.extend([pat, pat, pat])

    sort = (filters.get("sort") or "updated").lower()
    if sort == "deadline":
        query += " ORDER BY CASE WHEN deadline IS NULL OR deadline = '' THEN 1 ELSE 0 END, deadline ASC, id DESC"
    elif sort == "company":
        query += " ORDER BY company COLLATE NOCASE ASC, id DESC"
    elif sort == "follow_up":
        query += " ORDER BY CASE WHEN follow_up_date IS NULL OR follow_up_date = '' THEN 1 ELSE 0 END, follow_up_date ASC, id DESC"
    else:
        query += " ORDER BY updated_at DESC, id DESC"

    cursor.execute(query, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_application_by_id(user_id: int, app_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM applications WHERE id = ? AND user_id = ?", (app_id, user_id))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    app_dict = dict(row)
    cursor.execute(
        "SELECT id, previous_status, new_status, note, changed_at FROM application_status_history WHERE application_id = ? AND user_id = ? ORDER BY id ASC",
        (app_id, user_id),
    )
    app_dict["status_history"] = [dict(h) for h in cursor.fetchall()]
    conn.close()
    return app_dict


def update_application(user_id: int, app_id: int, data: dict) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM applications WHERE id = ? AND user_id = ?", (app_id, user_id))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        return False
    existing_dict = dict(existing)

    allowed = [
        "company", "position", "original_platform", "employment_type", "work_mode",
        "location", "application_url", "original_listing_url", "current_status",
        "saved_date", "applied_date", "deadline", "assessment_date", "interview_date",
        "follow_up_date", "notes", "recruiter_name", "recruiter_email",
        "recruiter_notes", "offer_details",
    ]
    set_clauses = []
    params = []
    for f in allowed:
        if f in data:
            set_clauses.append(f"{f} = ?")
            val = data[f]
            if isinstance(val, str):
                val = val.strip()
            params.append(val if val != "" else None)

    new_status = data.get("current_status")
    if new_status == "Applied" and "applied_date" not in data and not existing_dict.get("applied_date"):
        set_clauses.append("applied_date = ?")
        params.append(datetime.now(timezone.utc).strftime("%Y-%m-%d"))

    if not set_clauses:
        conn.close()
        return False

    set_clauses.append("updated_at = CURRENT_TIMESTAMP")
    sql = f"UPDATE applications SET {', '.join(set_clauses)} WHERE id = ? AND user_id = ?"
    params.extend([app_id, user_id])
    cursor.execute(sql, params)

    # Record immutable status transition when status changes
    if new_status and new_status != existing_dict["current_status"]:
        cursor.execute("""
            INSERT INTO application_status_history (application_id, user_id, previous_status, new_status, note)
            VALUES (?, ?, ?, ?, ?)
        """, (
            app_id,
            user_id,
            existing_dict["current_status"],
            new_status,
            (data.get("status_note") or "").strip() or None,
        ))

    conn.commit()
    conn.close()
    return True


def delete_application(user_id: int, app_id: int) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM applications WHERE id = ? AND user_id = ?", (app_id, user_id))
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def get_application_history(user_id: int, app_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM applications WHERE id = ? AND user_id = ?", (app_id, user_id))
    if not cursor.fetchone():
        conn.close()
        return None
    cursor.execute(
        "SELECT id, application_id, previous_status, new_status, note, changed_at FROM application_status_history WHERE application_id = ? AND user_id = ? ORDER BY id ASC",
        (app_id, user_id),
    )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_application_analytics(user_id: int, window: str = "all") -> dict:
    """Computes real DB analytics for the authenticated user within the requested date window."""
    conn = get_db()
    cursor = conn.cursor()

    where_sql = "WHERE user_id = ?"
    params = [user_id]
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%d")

    window = (window or "all").lower()
    if window in ("7d", "30d", "90d"):
        days = int(window[:-1])
        cutoff = (now - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        where_sql += " AND created_at >= ?"
        params.append(cutoff)

    cursor.execute(f"SELECT * FROM applications {where_sql}", params)
    apps = [dict(r) for r in cursor.fetchall()]

    status_counts = {s: 0 for s in APPLICATION_STATUSES}
    by_source = {}
    by_employment_type = {}
    timeline_counts = {}

    for app in apps:
        st = app.get("current_status") or "Saved"
        status_counts[st] = status_counts.get(st, 0) + 1

        src = app.get("original_platform") or "Direct"
        by_source[src] = by_source.get(src, 0) + 1

        emp = app.get("employment_type") or "Unknown"
        by_employment_type[emp] = by_employment_type.get(emp, 0) + 1

        day_key = (app.get("applied_date") or app.get("saved_date") or (app.get("created_at") or "")[:10])
        if day_key:
            timeline_counts[day_key] = timeline_counts.get(day_key, 0) + 1

    total = len(apps)
    total_saved = status_counts["Saved"]
    preparing = status_counts["Preparing Application"]
    applied = status_counts["Applied"]
    assessments = status_counts["Online Assessment"]
    interviews = status_counts["Interview Scheduled"] + status_counts["Interview Completed"]
    offers = status_counts["Offer Received"]
    rejections = status_counts["Rejected"]
    withdrawn = status_counts["Withdrawn"]

    # Submitted = all stages beyond Saved & Preparing Application
    total_applied = sum(
        status_counts[s]
        for s in (
            "Applied",
            "Online Assessment",
            "Interview Scheduled",
            "Interview Completed",
            "Offer Received",
            "Rejected",
            "Withdrawn",
        )
    )
    pending = applied + assessments + status_counts["Interview Scheduled"] + status_counts["Interview Completed"]

    # Avoid misleading conversion rates when denominator < 3
    sufficient_data = total_applied >= 3
    offer_rate = round((offers / total_applied) * 100, 1) if sufficient_data else None
    interview_rate = round(((interviews + offers) / total_applied) * 100, 1) if sufficient_data else None

    # Upcoming events (always evaluated on all active user applications from today onwards)
    cursor.execute("""
        SELECT id, company, position, current_status, assessment_date, interview_date, follow_up_date, deadline
        FROM applications
        WHERE user_id = ? AND current_status NOT IN ('Rejected', 'Withdrawn')
    """, (user_id,))
    active_rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

    upcoming_assessments = sorted(
        [
            {"id": r["id"], "company": r["company"], "position": r["position"], "date": r["assessment_date"]}
            for r in active_rows
            if r.get("assessment_date") and r["assessment_date"] >= today_str
        ],
        key=lambda x: x["date"],
    )
    upcoming_interviews = sorted(
        [
            {"id": r["id"], "company": r["company"], "position": r["position"], "date": r["interview_date"]}
            for r in active_rows
            if r.get("interview_date") and r["interview_date"] >= today_str
        ],
        key=lambda x: x["date"],
    )
    upcoming_follow_ups = sorted(
        [
            {"id": r["id"], "company": r["company"], "position": r["position"], "date": r["follow_up_date"]}
            for r in active_rows
            if r.get("follow_up_date") and r["follow_up_date"] >= today_str
        ],
        key=lambda x: x["date"],
    )

    funnel = [
        {"stage": "Tracked Total", "count": total},
        {"stage": "Submitted (Applied+)", "count": total_applied},
        {"stage": "Assessments", "count": assessments + interviews + offers},
        {"stage": "Interviews", "count": interviews + offers},
        {"stage": "Offers", "count": offers},
    ]

    applications_over_time = [
        {"date": d, "count": timeline_counts[d]} for d in sorted(timeline_counts.keys())
    ]

    return {
        "window": window,
        "total": total,
        "total_saved": total_saved,
        "preparing": preparing,
        "total_applied": total_applied,
        "assessments": assessments,
        "interviews": interviews,
        "offers": offers,
        "rejections": rejections,
        "withdrawn": withdrawn,
        "pending": pending,
        "sufficient_data_for_rates": sufficient_data,
        "interview_rate": interview_rate,
        "offer_rate": offer_rate,
        "funnel": funnel,
        "by_status": status_counts,
        "by_source": by_source,
        "by_employment_type": by_employment_type,
        "applications_over_time": applications_over_time,
        "upcoming_assessments": upcoming_assessments,
        "upcoming_interviews": upcoming_interviews,
        "upcoming_follow_ups": upcoming_follow_ups,
    }


def log_audit_event(user_id, action: str, target_type: str = None, target_id: str = None, ip_address: str = None, details: str = None):
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO audit_logs (user_id, action, target_type, target_id, ip_address, details) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, action, target_type, str(target_id) if target_id is not None else None, ip_address, details),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def check_database_health() -> dict:
    """Performs a fast SQLite readiness, WAL mode, size, and integrity check."""
    import time
    t0 = time.perf_counter()
    db_path = os.environ.get("CAREER_COMPASS_DB", DB_PATH)
    try:
        conn = get_db()
        conn.execute("SELECT 1").fetchone()
        jm_row = conn.execute("PRAGMA journal_mode").fetchone()
        qc_row = conn.execute("PRAGMA quick_check(1)").fetchone()
        mig_row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        conn.close()
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        size_bytes = os.path.getsize(db_path) if db_path != ":memory:" and os.path.exists(db_path) else 0
        integrity_ok = bool(qc_row and str(qc_row[0]).lower() == "ok")
        return {
            "ok": integrity_ok,
            "latency_ms": latency_ms,
            "journal_mode": str(jm_row[0]).lower() if jm_row else "unknown",
            "schema_version": int(mig_row[0] or 0) if mig_row else 0,
            "integrity": str(qc_row[0]) if qc_row else "unknown",
            "size_bytes": size_bytes,
        }
    except Exception as e:
        return {
            "ok": False,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "error": type(e).__name__,
        }


def backup_database(dest_path: str) -> dict:
    """Creates an online consistent SQLite snapshot using sqlite3.Connection.backup()."""
    if not dest_path or not isinstance(dest_path, str):
        raise ValueError("Destination backup path is required.")
    src_conn = get_db()
    dst_conn = sqlite3.connect(dest_path, timeout=15)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()
    try:
        os.chmod(dest_path, 0o600)
    except Exception:
        pass
    return {"path": dest_path, "size_bytes": os.path.getsize(dest_path)}


if __name__ == "__main__":
    init_db()
    print("Database initialized and migrated successfully!")
