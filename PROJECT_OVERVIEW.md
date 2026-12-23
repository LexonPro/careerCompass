# Career Compass: Project Overview & Implementation Guide 🧭🚀

This document provides a condensed architectural summary of **Career Compass**. For the complete technical guide (database schema, scoring formulas, all 24 discovery sources, API contracts, and security controls), see [DOCUMENTATION.md](DOCUMENTATION.md).

> [!NOTE]
> This project is designed as a B.Tech Mini Project, focused on bridging the gap between students' current skills and industry requirements through AI-driven resume analysis and career roadmapping.

---

## 📌 1. Project Purpose & Problem Statement

Graduating students often face challenges when entering the job market:
1. **Un-optimized Resumes**: Most resumes lack ATS-friendly formatting, leading to automated rejections.
2. **Skill Gaps**: Students are unaware of the tools and frameworks actively used in the industry.
3. **Lack of Direction**: Students struggle to identify which job profiles (e.g., Data Engineer, Full Stack) fit their existing skills.

**Career Compass** solves this by providing an intelligent pipeline to analyze resumes, score them against industry standards, detect skill gaps, and provide actionable, step-by-step learning roadmaps.

---

## ✨ 2. Core Features Implemented

*   **📄 Resume Parsing Engine**: Extracts raw text from uploaded resumes (PDF or DOCX).
*   **📊 ATS Compatibility Scorer**: Calculates a match score against target job descriptions using Natural Language Processing (NLP).
*   **🔍 Skill Gap Analysis**: Compares a student's parsed skills against industry taxonomies and optional custom job descriptions, highlighting missing core and bonus technologies.
*   **🚀 Personalized Roadmap**: Generates a tailored step-by-step learning path to bridge identified skill gaps.
*   **🎯 Explore Opportunities & Live Aggregation**: Discovers internships, full-time jobs, part-time roles, fellowships, apprenticeships, and graduate programs via official company career APIs (Greenhouse, Lever, Ashby), public feeds (Remotive, Arbeitnow, Jobicy, Himalayas, Unstop), optional partner APIs/RSS, and external-search portals with server-side multi-select filtering and deduplication.
*   **📋 My Applications & Analytics**: Authenticated, user-isolated Kanban & Table tracker across 9 pipeline stages with immutable status history, reminders, explainable profile recommendations, and real-time analytics.
*   **🤖 AI Career Chatbot**: An interactive assistant powered by generative AI (with domain-aware fallback) to help with interview prep and career questions.

---

## 🏗️ 3. System Architecture & Data Flow

The application follows a standard Client-Server architecture with a dedicated NLP/AI processing pipeline.

```mermaid
graph TD;
    Client[User Browser UI] -->|Upload Resume (PDF/DOCX)| Flask[Flask Server Backend]
    Flask -->|Parse Text| Parser[Parser Engine]
    Parser -->|Raw Text| ATS[ATS & NLP Engine]
    ATS -->|Extract Skills & Score| Flask
    Flask -->|Save History| DB[(SQLite Database)]
    Flask -->|Generate Roadmap & Advice| Gemini[Gemini AI Chatbot API]
    Gemini --> Flask
    Flask -->|Return Dashboard Data| Client
```

### The End-to-End Execution Flow:
1.  **Ingestion**: The user uploads their resume via the web interface. `app.py` receives the file.
2.  **Extraction**: The `parser_engine.py` reads the file using `PyMuPDF` (for PDFs) or `python-docx` (for Word documents) and extracts the raw text.
3.  **NLP Processing**: The `ats_engine.py` takes the raw text. It uses `spaCy` for Named Entity Recognition (to find skills, education, etc.) and `scikit-learn`'s TF-IDF vectorizer to calculate the cosine similarity between the resume and standard job descriptions.
4.  **AI Generation**: The `ai_chatbot.py` leverages the `google-generativeai` (Gemini API) to provide intelligent feedback, suggest action verbs, and answer career queries.
5.  **Presentation**: The backend aggregates these scores, skill gaps, and roadmaps, and renders them dynamically on the Graphite Dark/Light workspace dashboard using semantic HTML/CSS and inline SVG gauges and charts.

---

## 🛠️ 4. Technology Stack Breakdown

| Layer | Technologies Used | Purpose |
| :--- | :--- | :--- |
| **Frontend** | HTML5, CSS3, Vanilla JS, Inline SVGs | Delivers a responsive Graphite Dark/Light sidebar UI with SVG gauges and trend charts. |
| **Backend** | Python 3.11+, Flask 3.1+ | Serves web pages, enforces RBAC/CSRF/CSP/rate limiting, and manages file uploads. |
| **Database** | SQLite3 (`database.py`) | Stores user profiles and tracks historical resume scores. |
| **NLP & AI** | `spaCy`, `scikit-learn`, Gemini API | Performs keyword matching, TF-IDF cosine similarity, and generative AI responses. |
| **Utilities** | `PyMuPDF` (`fitz`), `python-docx` | Extracts text from binary document formats. |

---

## ⚙️ 5. Implementation Strategy (How it works in the code)

If you need to explain how the codebase is structured and implemented to your professors or team, here is the breakdown of the major components:

### 1. The Web Server (`app.py`)
This is the entry point of the application. It initializes the Flask app, sets up the SQLite database connection, and defines the routes (e.g., `/`, `/upload`, `/chat`). It acts as the orchestrator, taking user requests and calling the appropriate internal engines.

### 2. The Text Extractor (`parser_engine.py`)
Implementation focuses on robustness. It uses `fitz` (PyMuPDF) to iterate over PDF pages and extract text blocks. If the file is a `.docx`, it uses `docx` to read paragraphs. The goal is to clean out formatting and return pure string data for the NLP engine.

### 3. The Scoring Engine (`ats_engine.py` & `train_kaggle_model.py`)
This is the brain of the ATS scoring. We use **Term Frequency-Inverse Document Frequency (TF-IDF)** to convert text into mathematical vectors. We then calculate the **Cosine Similarity** between the resume vector and a job description vector. The higher the similarity, the better the ATS score. `train_kaggle_model.py` indicates that a machine learning model is trained on a dataset (`kaggle_resume_dataset.csv`) to classify roles or extract standard vocabularies.

### 4. The AI Assistant (`ai_chatbot.py`)
This module encapsulates the Google Gemini API. It sets up the generative model with specific prompts (system instructions) so that the AI behaves specifically as a career advisor, rather than a generic chatbot.

### 5. Persistent Storage & Migrations (`database.py`, `migrations.py`)
Uses SQLite with forward-only versioned migrations (`schema_migrations`), indexed opportunity discovery tables, user accounts/profiles (`auth.py`), and user-isolated application tracking with immutable `application_status_history`.

### 6. Discovery, Sync & Application Management (`opportunity_aggregator.py`, `sync_service.py`, `recommender.py`)
Aggregates listings via official/public APIs and RSS feeds with strict normalization, SHA-256 deduplication preserving cross-source provenance, failure-isolated sync logging, explainable profile matching, Kanban/Table workflows, and application funnel analytics.

### 7. Automated Test Suite (`test_app.py`)
Tests resume parsing (PDF/DOCX/TXT + signature/zip-bomb rejection + special character skills), TF-IDF & custom JD scoring, ML role prediction, strict normalization & deduplication, mocked connector failure isolation, full multi-select filter combinations, two-user & guest session isolation, immutable status history, analytics, CSV formula sanitization, rate limiting, RBAC admin enforcement, CSRF & Origin validation, strict CSP headers, SSRF checks, error key redaction, and HTML/CSS integrity against an isolated temporary database.

---

## 🔮 6. Future Expansion (Roadmap)

To further improve the project in the future, you can implement:
- **Live Job Matching**: Calling APIs from LinkedIn or Indeed to suggest actual job postings based on the ATS score.
- **Automated Social Profiling**: Scraping or pulling data from a user's GitHub or LinkedIn to supplement their resume.
- **Cover Letter Generation**: Using the Gemini API to draft customized cover letters.
