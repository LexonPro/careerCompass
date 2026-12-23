# Career Compass: AI-Powered Career Guidance & Resume Analyzer 🧭🚀

[![Python Version](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/framework-Flask%203.1-green.svg)](https://flask.palletsprojects.com/)
[![License](https://img.shields.io/badge/license-MIT-orange.svg)](LICENSE)
[![Status](https://img.shields.io/badge/status-Active%20Development-brightgreen.svg)]()

> **B.Tech Mini Project (2026 Batch)**  
> **Department of Computer Science & Engineering (Data Science)**  
> **G. L. Bajaj Institute of Technology & Management, Greater Noida**

> **Full Technical Reference**: See [DOCUMENTATION.md](DOCUMENTATION.md) for complete system details, ATS/ML scoring formulas, all 24 discovery sources, database schema, REST API reference, and security hardening controls.

---

## 📌 Problem Statement: The Student Employment & Guidance Gap

Graduating engineering students face four major roadblocks in the modern job market:
1. **Un-optimized Resumes**: Most student resumes lack ATS-friendly formatting, standard keywords, and parsing structure, causing immediate rejection by automated screeners.
2. **Lack of Career Direction**: Students struggle to identify which job profiles (e.g., Data Engineer, Full Stack, SDE) best align with their technical background.
3. **Invisible Skill Gaps**: Students are unaware of the critical tech-stack differences between college curricula and current industry requirements.
4. **No Actionable Roadmap**: Students lack a personalized step-by-step learning guide to systematically acquire missing competencies.

---

## ✨ Features & Capabilities

Career Compass provides an intelligent end-to-end pipeline to solve these challenges:

- 📄 **Resume Ingestion & Parsing**: Upload PDF, DOCX, or TXT files (up to 10 MB, validated by signature & zip-bomb guards). Parses text safely using `PyMuPDF` (`fitz`) and `python-docx`.
- 📊 **ATS Compatibility Score Engine**: Calculates keyword density, section readability, and cosine match scores against target roles and optional custom job descriptions using `scikit-learn` TF-IDF.
- 🔍 **Skill Gap Detector**: Instantly flags missing core & bonus frameworks, languages, and tools required for specific industry roles and custom JDs.
- 🎯 **Career Goal Benchmark**: Target role selection and 6-track ML classification (`91.67%` validation accuracy) across SDE, Data Engineer, Full Stack Developer, Data Scientist, AI/ML Engineer, and DevOps Engineer.
- 🚀 **Personalized Roadmap Generator**: Curated step-by-step learning milestones, recommended projects, and action-verb resume enhancements.
- 🔑 **Job Keyword Booster**: One-click copyable keywords tailored to bridge role and JD gaps.
- 🎯 **Explore Opportunities (Live Discovery & Filtering)**: Aggregates internships, full-time, part-time, graduate programs, fellowships, and apprenticeships from official company career APIs (Greenhouse, Lever, Ashby), public feeds (Remotive, Arbeitnow, Jobicy, Himalayas, Unstop), optional partner APIs (Adzuna, JSearch, RSS/Atom), and provides deep-search links for external-search-only portals (Internshala, Wellfound, LinkedIn, Indeed India, Naukri, Foundit, The Muse, YC Work at a Startup, AICTE, NCS, Government & University career pages).
- 📋 **My Applications (Kanban & Table)**: Authenticated, user-isolated tracker across 9 application stages (`Saved` → `Offer Received` / `Rejected` / `Withdrawn`) with immutable status transition history, assessment/interview/follow-up reminders, notes, recruiter details, and sanitized CSV export.
- 📊 **Application Analytics & Personalized Matching**: Real-time funnel, source/type breakdowns, upcoming interviews/assessments, and explainable opportunity recommendations derived from your Resume Analyzer skills and Profile preferences.
- 🤖 **AI Career Mentor**: Interactive Q&A assistant (`google-generativeai` + rule-based fallback incl. 10-question interview prep kits).
- 🔒 **Security Hardening**: `scrypt` password hashing, `user`/`admin` RBAC, per-session scan isolation, `X-CSRF-Token` + Origin checks, strict CSP without inline script execution, SSRF DNS/IP blocking, and sliding-window rate limiting.
- 📈 **Score Progress & Scan History**: Tracks historical ATS and Readiness scores with calibrated inline SVG trend charts and saved report reload/delete support.

---

## 🏗️ System Architecture & Data Flow

```text
+------------------+         +------------------+         +----------------------+
|   User Client    | ------> |   Flask Server   | ------> |  SQLite Database     |
| Graphite CSS/JS  | <------ |  (Python 3.11+)  | <------ | (3 Versioned Migs)   |
+------------------+         +------------------+         +----------------------+
                                      |
                                      v
                             +------------------+
                             |   AI NLP Engine  |
                             |  spaCy & TF-IDF  |
                             +------------------+
```

### End-to-End Pipeline:
1. **Ingestion**: File upload → PyMuPDF / python-docx signature check & text extraction.
2. **Analysis**: `spaCy` NER + TF-IDF Cosine Similarity + scikit-learn role classifier → ATS match score, Readiness scorecard & skill gap extraction.
3. **Output**: Graphite Dark/Light workspace displaying SVG gauges, gap analysis, enhancement tips, study roadmap, live opportunity matches, and application analytics.

---

## 🛠️ Technical Stack & Tooling

| Component | Technologies Used |
| :--- | :--- |
| **Frontend UI** | Semantic HTML5, CSS3 (Graphite Dark & Light Design Tokens, Responsive Drawers), Vanilla JS (ES6+), Inline SVGs & Gauges |
| **Backend Core** | Python 3.11+, Flask 3.1+ Web Framework, RBAC (`user`/`admin`), `X-CSRF-Token` & Strict CSP Headers, RESTful JSON APIs |
| **NLP & AI Engine** | `spaCy` (`en_core_web_sm`), `scikit-learn` (TF-IDF & Cosine Similarity), `google-generativeai` (Gemini API) |
| **Database & Utilities** | SQLite3 Database with Indexes & Migrations, `PyMuPDF` (`fitz`), `python-docx` |
| **Test Suite** | Python `unittest` (`14` test cases against isolated temp DB via `CAREER_COMPASS_DB`) |

---

## 📂 Project Directory Structure

```text
careerCompass/
├── app.py                      # Flask Server Entry Point, Security Headers, Discovery, Applications & ATS Routes
├── auth.py                     # Session Auth, Password Hashing, RBAC, CSRF, SSRF & Rate Limiting
├── database.py                 # SQLite Data Access Layer, Multi-Select Filters & Analytics Queries
├── migrations.py               # Versioned Forward-Only SQLite Schema Migrations (001–003)
├── opportunity_aggregator.py   # Normalization, Validation, Deduplication & Freshness Engine
├── sync_service.py             # Official/Public/RSS Source Connectors, Retries & Sync Scheduler
├── recommender.py              # Explainable Personalized Opportunity Matching Engine
├── parser_engine.py            # Resume Ingestion (PDF/DOCX/TXT Extractor & Skill Aliases)
├── ats_engine.py               # TF-IDF, Custom JD Alignment & ML Role Classifier
├── train_kaggle_model.py       # ML Classifier Training Script
├── ai_chatbot.py               # Career Guidance AI Assistant (Gemini + Fallback)
├── test_app.py                 # Automated Unit, Integration & Security Test Suite (14 cases)
├── DOCUMENTATION.md            # Complete System, API, Database & Security Reference
├── PROJECT_OVERVIEW.md         # Condensed Architecture Overview
├── .env.example                # Optional Environment Variables Reference
├── requirements.txt            # Python Dependencies
├── static/                     # Web Assets (Graphite CSS Design System & Frontend ES6 Application)
└── templates/index.html        # Accessible 6-Tab Workspace Interface & Modals
```

---

## 📡 Discovery, Applications & Auth REST API

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/auth/csrf`, `/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me` | `POST`/`GET` | CSRF token, session authentication & user state |
| `/api/profile` | `GET`/`PUT`/`PATCH` | User career preferences & auto-synced resume skills |
| `/api/roles`, `/api/analyze`, `/api/history`, `/api/history/<id>`, `/api/chat` | `GET`/`POST`/`DELETE` | Role benchmarks, resume audit, owner-scoped history & mentor chat |
| `/api/opportunities` & `/api/opportunities/search` | `GET` | Server-side multi-select filtering (`employment_type`, `work_mode`, `domain`, `location`, `stipend_bracket`, `experience`, `posted_after`, `deadline_before`, `source`, `search`, `sort`, `page`, `page_size`) |
| `/api/opportunities/latest`, `/api/opportunities/recommended`, `/api/opportunities/sources` | `GET` | Latest listings, explainable recommendations & source integration registry |
| `/api/opportunities/<id>` & `/api/opportunities/<id>/report` | `GET`/`POST` | Listing detail view & authenticated incorrect-listing reports |
| `/api/opportunities/sync`, `/api/opportunities/sync/<source_id>`, `/api/opportunities/sync/status`, `/api/admin/audit-logs` | `POST`/`GET` | **Admin-only** manual/scheduled source synchronization, sync logs & security audit logs |
| `/api/applications`, `/api/applications/<id>` | `GET`/`POST`/`PATCH`/`DELETE` | User-isolated application management |
| `/api/applications/<id>/history` | `GET` | Immutable status transition history |
| `/api/applications/analytics`, `/api/applications/export` | `GET` | Pipeline analytics (`7d`/`30d`/`90d`/`all`) & sanitized CSV export |

---

## 🚀 Quick Start & Installation Guide

### Prerequisites
- Python 3.11+ installed
- Git

### 1. Clone the Repository
```bash
git clone https://github.com/LexonPro/careerCompass.git
cd careerCompass
```

### 2. Set Up Virtual Environment (Recommended)
```bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### 4. Run Automated Tests
```bash
python -m unittest test_app.py -v
```

### 5. Set Environment Variables (Optional)
Copy `.env.example` to `.env` to configure `CAREER_COMPASS_SECRET_KEY`, `CAREER_COMPASS_ADMIN_EMAILS`, `GEMINI_API_KEY`, or optional job board APIs.

### 6. Run the Application
```bash
python app.py
```
Open your browser and navigate to `http://127.0.0.1:5000` (`FLASK_DEBUG=0` by default).

---

## 👥 Student Team & Guide

* **Project Guide**: Ms. Shweta Kushwaha (Dept. of Data Science)
* **Student Team**:
  - Shikhar Maurya
  - Shivansh Rai
  - Shivansh Gupta
  - Shivharsh Tiwari

---

## 📜 License

Distributed under the MIT License. See `LICENSE` for more information.
