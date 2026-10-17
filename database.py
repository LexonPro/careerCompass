import sqlite3
import json
import os

DB_PATH = os.environ.get("CAREER_COMPASS_DB", os.path.join(os.path.dirname(__file__), "career_compass.db"))

def get_db():
    db_path = os.environ.get("CAREER_COMPASS_DB", DB_PATH)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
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
        core_skills TEXT NOT NULL,       -- JSON list
        optional_skills TEXT NOT NULL,   -- JSON list
        recommended_projects TEXT NOT NULL, -- JSON list
        learning_roadmap TEXT NOT NULL   -- JSON list of stages
    )
    """)

    # Table for tracking user opportunities (jobs, internships, hackathons, contests)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS opportunities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        company TEXT NOT NULL,
        category TEXT NOT NULL CHECK (category IN ('Job','Internship','Hackathon','Contest / Fellowship')),
        platform TEXT DEFAULT 'Direct',
        status TEXT NOT NULL DEFAULT 'Applied' CHECK (status IN ('Saved','Applied','Under Review','Interviewing','Offer','Rejected')),
        applied_date TEXT,
        deadline TEXT,
        interview_date TEXT,
        opportunity_url TEXT,
        notes TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opportunities_status ON opportunities(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_opportunities_category ON opportunities(category)")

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
    conn.close()

def save_scan(user_name, target_role, ats_score, readiness_score, details):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO scans (user_name, target_role, ats_score, readiness_score, details_json)
    VALUES (?, ?, ?, ?, ?)
    """, (user_name, target_role, ats_score, readiness_score, json.dumps(details)))
    conn.commit()
    scan_id = cursor.lastrowid
    conn.close()
    return scan_id

def get_recent_scans(limit=10):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_name, target_role, ats_score, readiness_score, timestamp FROM scans ORDER BY id DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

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
    cursor.execute("SELECT role_name, description FROM skills_taxonomy ORDER BY role_name ASC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ==========================================
# OPPORTUNITY RADAR HELPER & CRUD FUNCTIONS
# ==========================================

def escape_like(query: str) -> str:
    """Escapes backslash, percent, and underscore characters for SQL LIKE with ESCAPE '\\'."""
    return query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')

def create_opportunity(data: dict) -> int:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO opportunities (
        title, company, category, platform, status,
        applied_date, deadline, interview_date, opportunity_url, notes
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data.get("title", "").strip(),
        data.get("company", "").strip(),
        data.get("category", "").strip(),
        data.get("platform", "Direct").strip() if data.get("platform") else "Direct",
        data.get("status", "Applied").strip() if data.get("status") else "Applied",
        data.get("applied_date") or None,
        data.get("deadline") or None,
        data.get("interview_date") or None,
        data.get("opportunity_url") or None,
        data.get("notes") or None
    ))
    conn.commit()
    opp_id = cursor.lastrowid
    conn.close()
    return opp_id

def get_all_opportunities(category=None, status=None, search=None, sort="updated"):
    conn = get_db()
    cursor = conn.cursor()
    
    query = "SELECT * FROM opportunities WHERE 1=1"
    params = []
    
    if category:
        query += " AND category = ?"
        params.append(category)
        
    if status:
        query += " AND status = ?"
        params.append(status)
        
    if search:
        escaped_search = escape_like(search.strip())
        query += " AND (title LIKE ? ESCAPE '\\' OR company LIKE ? ESCAPE '\\' OR platform LIKE ? ESCAPE '\\')"
        pattern = f"%{escaped_search}%"
        params.extend([pattern, pattern, pattern])
        
    # Whitelist sort value; unknown -> updated
    if sort == "deadline":
        query += " ORDER BY CASE WHEN deadline IS NULL OR deadline = '' THEN 1 ELSE 0 END, deadline ASC, id DESC"
    elif sort == "company":
        query += " ORDER BY company COLLATE NOCASE ASC, id DESC"
    else:  # "updated" (default)
        query += " ORDER BY updated_at DESC, id DESC"
        
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_opportunity_by_id(opp_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def update_opportunity(opp_id: int, data: dict) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    
    allowed_fields = [
        "title", "company", "category", "platform", "status",
        "applied_date", "deadline", "interview_date", "opportunity_url", "notes"
    ]
    set_clauses = []
    params = []
    
    for field in allowed_fields:
        if field in data:
            set_clauses.append(f"{field} = ?")
            val = data[field]
            if isinstance(val, str) and field in ("title", "company", "category", "platform", "status"):
                val = val.strip()
            params.append(val if val != "" else (None if field in ("applied_date", "deadline", "interview_date", "opportunity_url", "notes") else val))
            
    if not set_clauses:
        conn.close()
        return False
        
    set_clauses.append("updated_at = CURRENT_TIMESTAMP")
    sql = f"UPDATE opportunities SET {', '.join(set_clauses)} WHERE id = ?"
    params.append(opp_id)
    
    cursor.execute(sql, params)
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated

def update_opportunity_status(opp_id: int, status: str) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE opportunities
    SET status = ?, updated_at = CURRENT_TIMESTAMP
    WHERE id = ?
    """, (status.strip(), opp_id))
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated

def delete_opportunity(opp_id: int) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM opportunities WHERE id = ?", (opp_id,))
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted

def get_opportunity_stats():
    conn = get_db()
    cursor = conn.cursor()
    
    # Status counts
    cursor.execute("""
    SELECT status, COUNT(*) as cnt
    FROM opportunities
    GROUP BY status
    """)
    status_counts = {row["status"]: row["cnt"] for row in cursor.fetchall()}
    
    # Category counts
    cursor.execute("""
    SELECT category, COUNT(*) as cnt
    FROM opportunities
    GROUP BY category
    """)
    cat_counts = {row["category"]: row["cnt"] for row in cursor.fetchall()}
    conn.close()
    
    saved = status_counts.get("Saved", 0)
    applied = status_counts.get("Applied", 0)
    under_review = status_counts.get("Under Review", 0)
    interviewing = status_counts.get("Interviewing", 0)
    offer = status_counts.get("Offer", 0)
    rejected = status_counts.get("Rejected", 0)
    
    total = saved + applied + under_review + interviewing + offer + rejected
    in_progress = applied + under_review
    
    active_denominator = total - saved
    if active_denominator > 0:
        conversion_rate = round((offer / active_denominator) * 100, 1)
    else:
        conversion_rate = 0.0
        
    by_category = {
        "Job": cat_counts.get("Job", 0),
        "Internship": cat_counts.get("Internship", 0),
        "Hackathon": cat_counts.get("Hackathon", 0),
        "Contest / Fellowship": cat_counts.get("Contest / Fellowship", 0)
    }
    
    return {
        "total": total,
        "saved": saved,
        "applied": applied,
        "under_review": under_review,
        "interviewing": interviewing,
        "offer": offer,
        "rejected": rejected,
        "in_progress": in_progress,
        "conversion_rate": conversion_rate,
        "by_category": by_category
    }

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
