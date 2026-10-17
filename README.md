# Career Compass: AI-Powered Career Guidance & Resume Analyzer 🧭🚀

[![Python Version](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/framework-Flask%203.0-green.svg)](https://flask.palletsprojects.com/)
[![License](https://img.shields.io/badge/license-MIT-orange.svg)](LICENSE)
[![Status](https://img.shields.io/badge/status-Active%20Development-brightgreen.svg)]()

> **B.Tech Mini Project (2026 Batch)**  
> **Department of Computer Science & Engineering (Data Science)**  
> **G. L. Bajaj Institute of Technology & Management, Greater Noida**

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

- 📄 **Resume Ingestion & Parsing**: Upload PDF or DOCX files. Parses raw text using `PyMuPDF` (`fitz`) and `python-docx`.
- 📊 **ATS Compatibility Score Engine**: Calculates keyword density, section readability, and cosine match scores against target job descriptions using `scikit-learn` TF-IDF.
- 🔍 **Skill Gap Detector**: Instantly flags missing frameworks, languages, and tools required for specific industry roles.
- 🎯 **Career Goal Benchmark**: Target role selection across SDE, Data Engineer, Full Stack Developer, Data Scientist, AI/ML Engineer, and DevOps.
- 🚀 **Personalized Roadmap Generator**: Curated step-by-step learning milestones, recommended projects, and free learning resources.
- ✍️ **Resume Enhancer**: Action-verb driven bullet-point rewrite suggestions to maximize callback rates.
- 🔑 **Job Keyword Booster**: Resume-ready keyword suggestions to bypass corporate ATS filters.
- 🎯 **Opportunity Radar**: Centralized tracker for Jobs, Internships, Hackathons, and Contests/Fellowships with deadline urgency badges, inline status transitions, KPI metrics (Active, In-Progress, Offers, Success Rate), and instant "Prep with AI" interview prompt integration.
- 🤖 **AI Career Chatbot**: Interactive Q&A assistant for interview preparation and career readiness.
- 📈 **Overall Readiness Scorecard**: Combined percentage rating reflecting overall candidate preparation.

---

## 🏗️ System Architecture & Data Flow

```
+------------------+         +------------------+         +----------------------+
|   User Client    | ------> |   Flask Server   | ------> |  SQLite Database     |
| HTML5/CSS3/JS UI | <------ |  (Python 3.11+)  | <------ | (Profiles & History) |
+------------------+         +------------------+         +----------------------+
                                      |
                                      v
                             +------------------+
                             |   AI NLP Engine  |
                             |  spaCy & TF-IDF  |
                             +------------------+
```

### End-to-End Pipeline:
1. **Ingestion**: File upload $\rightarrow$ PyMuPDF / python-docx text extraction.
2. **Analysis**: spaCy NER + TF-IDF Cosine Similarity algorithm $\rightarrow$ ATS match score & skill gap extraction.
3. **Output**: Dynamic dashboard displaying scores, gap analysis, enhancement tips, and step-by-step roadmap.

---

## 🛠️ Technical Stack & Tooling

| Component | Technologies Used |
| :--- | :--- |
| **Frontend UI** | HTML5, CSS3 (Accessible Design Tokens, High-Contrast Themes), Vanilla JavaScript (ES6+), Chart.js |
| **Backend Core** | Python 3.11+, Flask 3.0 Web Framework, RESTful JSON APIs |
| **NLP & AI Engine** | `spaCy` (`en_core_web_sm`), `scikit-learn` (TF-IDF & Cosine Similarity), `google-generativeai` (Gemini API) |
| **Database & Utilities** | SQLite3 Database with Indexes, `PyMuPDF` (`fitz`), `python-docx` |
| **Test Suite** | Python `unittest`, isolated test DB fixtures via `CAREER_COMPASS_DB` |

---

## 📂 Project Directory Structure

```text
careerCompass/
├── app.py                      # Flask Server Entry Point & REST API Routes
├── database.py                 # SQLite Schema, Indexes, & Data Access Layer
├── parser_engine.py            # Resume Ingestion (PDF/DOCX Extractor)
├── ats_engine.py               # TF-IDF & Cosine Similarity Scorer
├── ai_chatbot.py               # Career Guidance AI Assistant
├── test_app.py                 # Automated Unit & Integration Tests (19 tests)
├── requirements.txt            # Python Dependencies
├── career_compass.pptx         # Project Presentation Deck
├── README.md                   # Project Documentation
├── static/                     # Web Assets
│   ├── css/
│   │   └── style.css           # Design Tokens, Accessibility Styles & Theme
│   └── js/
│       └── app.js              # Tab Navigation, Opportunity Tracker & ATS UI
└── templates/
    └── index.html              # Accessible Dual-Tab Interface & Modals
```

---

## 📡 Opportunity Radar REST API

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/opportunities` | `GET` | List opportunities with filtering (`category`, `status`, `search`, `sort`) |
| `/api/opportunities/export` | `GET` | Export opportunities as an Excel-compatible CSV file (respects active filters) |
| `/api/opportunities` | `POST` | Create a new opportunity (validates categories, dates, and safe URLs) |
| `/api/opportunities/<id>` | `GET` | Retrieve details for a single opportunity |
| `/api/opportunities/<id>` | `PUT` | Update opportunity fields |
| `/api/opportunities/<id>/status` | `PUT` | Quick inline status transition (`Saved`, `Applied`, etc.) |
| `/api/opportunities/<id>` | `DELETE` | Remove an opportunity |
| `/api/opportunities/stats` | `GET` | Calculate active count, in-progress count, offers, and success rate |

---

## 🚀 Quick Start & Installation Guide

### Prerequisites
- Python 3.10+ installed
- Git

### 1. Clone the Repository
```bash
git clone https://github.com/your-username/careerCompass.git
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

### 5. Set Environment Variables (Optional for Gemini API)
```bash
# On Windows PowerShell:
$env:GEMINI_API_KEY="your_api_key_here"

# On macOS/Linux:
export GEMINI_API_KEY="your_api_key_here"
```

### 6. Run the Application
```bash
python app.py
```
Open your browser and navigate to `http://127.0.0.1:5000` to view the dashboard!

---

## 🔮 Future Roadmap

- [ ] **Live Job Matching**: Integration with LinkedIn & Indeed APIs for real-time recommendations.
- [ ] **Social Profile Parser**: Automated extraction of GitHub repos and LinkedIn certifications.
- [ ] **AI Cover Letter Generator**: Custom cover letter creation tailored to specific job postings.
- [ ] **Score Progress Tracker**: Version history chart showing resume improvement over time.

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
