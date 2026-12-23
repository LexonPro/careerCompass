import io
import re
import zipfile

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf

try:
    import spacy
    try:
        _SPACY_NLP = spacy.load("en_core_web_sm")
    except Exception:
        _SPACY_NLP = None
except ImportError:  # pragma: no cover
    _SPACY_NLP = None

SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".txt")

# Common tech skill vocabulary for extraction (covers all seeded role taxonomies + industry terms)
SKILL_VOCABULARY = [
    "python", "java", "c++", "c", "c#", "javascript", "typescript", "html5", "css3",
    "react", "angular", "vue", "next.js", "node.js", "express", "flask", "django", "fastapi",
    "spring boot", "redux", "tailwind",
    "sql", "postgresql", "mysql", "sqlite", "mongodb", "redis", "snowflake", "oracle",
    "elasticsearch", "etl", "data warehouse", "data visualization", "statistics",
    "pandas", "numpy", "matplotlib", "seaborn", "scikit-learn", "spacy", "nltk",
    "tensorflow", "pytorch", "keras", "opencv", "spark", "hadoop", "pyspark",
    "kafka", "airflow", "dbt", "bigquery", "redshift",
    "aws", "azure", "gcp", "docker", "kubernetes", "git", "github", "gitlab",
    "jira", "linux", "bash", "ci/cd", "github actions", "terraform", "ansible",
    "jenkins", "prometheus", "grafana", "helm", "argo cd",
    "rest api", "graphql", "microservices", "jwt",
    "data structures", "algorithms", "system design", "object oriented programming",
    "unit testing", "multithreading",
    "machine learning", "deep learning", "nlp", "computer vision", "generative ai",
    "langchain", "transformers", "hugging face", "vector databases", "faiss",
    "llm fine-tuning", "onnx", "cuda", "tableau", "power bi",
]

# Map common resume variants / abbreviations to canonical skills in SKILL_VOCABULARY
SKILL_ALIASES = {
    "sklearn": ["scikit-learn"],
    "scikit learn": ["scikit-learn"],
    "huggingface": ["hugging face"],
    "oop": ["object oriented programming"],
    "object-oriented programming": ["object oriented programming"],
    "dsa": ["data structures", "algorithms"],
    "postgres": ["postgresql"],
    "k8s": ["kubernetes"],
    "powerbi": ["power bi"],
    "html": ["html5"],
    "css": ["css3"],
    "nodejs": ["node.js"],
    "reactjs": ["react"],
    "react.js": ["react"],
    "expressjs": ["express"],
    "express.js": ["express"],
    "nextjs": ["next.js"],
    "vuejs": ["vue"],
    "vue.js": ["vue"],
    "tailwind css": ["tailwind"],
    "tailwindcss": ["tailwind"],
    "rest apis": ["rest api"],
    "restful api": ["rest api"],
    "restful apis": ["rest api"],
    "restful web services": ["rest api"],
    "cicd": ["ci/cd"],
    "ci cd": ["ci/cd"],
    "github action": ["github actions"],
    "unit tests": ["unit testing"],
    "junit": ["unit testing"],
    "pytest": ["unit testing"],
    "vector db": ["vector databases"],
    "vector database": ["vector databases"],
    "chromadb": ["vector databases"],
    "pinecone": ["vector databases"],
    "argocd": ["argo cd"],
    "apache spark": ["spark"],
    "apache airflow": ["airflow"],
    "apache kafka": ["kafka"],
    "aws s3": ["aws"],
    "aws emr": ["aws"],
    "google cloud": ["gcp"],
    "shell scripting": ["bash"],
    "data warehousing": ["data warehouse"],
    "data pipelines": ["etl"],
    "llm": ["generative ai"],
    "llms": ["generative ai"],
    "large language models": ["generative ai"],
    "rag": ["generative ai"],
    "springboot": ["spring boot"],
}

ACTION_VERBS = [
    "developed", "built", "designed", "implemented", "engineered", "architected", "created",
    "optimized", "improved", "accelerated", "reduced", "increased", "maximized", "deployed",
    "integrated", "led", "lead", "spearheaded", "automated", "managed", "parsed", "analyzed",
    "trained", "launched", "maintained", "scaled", "mentored", "delivered", "collaborated",
    "migrated", "tested", "resolved", "coordinated", "published", "researched", "streamlined",
    "orchestrated", "established", "configured",
]


def _skill_pattern(term: str) -> str:
    """Builds a boundary-safe regex pattern for tech skills including C++, C#, Node.js, CI/CD."""
    escaped = re.escape(term)
    if term == "c":
        return r"(?<![a-z0-9+#-])c(?![a-z0-9+#-])"
    if term in ("c++", "c#"):
        return r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9+#])"
    return r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"


def extract_skills(text: str) -> list[str]:
    """Extracts canonical technical skills from arbitrary text (resume or job description)."""
    if not text:
        return []
    found_skills = set()
    text_lower = text.lower()

    for skill in SKILL_VOCABULARY:
        if re.search(_skill_pattern(skill), text_lower):
            found_skills.add(skill)

    for alias, canonical_list in SKILL_ALIASES.items():
        if re.search(_skill_pattern(alias), text_lower):
            for canonical in canonical_list:
                found_skills.add(canonical)

    return sorted(found_skills)


MAX_EXTRACTED_TEXT_CHARS = 120000
MAX_PDF_PAGES = 30
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_DOCX_ZIP_ENTRIES = 500


def extract_text_from_file(file_storage):
    """Extracts raw text safely from validated PDF, DOCX, or TXT uploads."""
    raw_filename = getattr(file_storage, "filename", "") or ""
    filename = raw_filename.lower().strip()

    if not any(filename.endswith(ext) for ext in SUPPORTED_EXTENSIONS):
        raise ValueError("Unsupported file format. Please upload a PDF, DOCX, or TXT file.")

    if hasattr(file_storage, "stream") and hasattr(file_storage.stream, "seek"):
        try:
            file_storage.stream.seek(0)
        except Exception:
            pass
    elif hasattr(file_storage, "seek"):
        try:
            file_storage.seek(0)
        except Exception:
            pass

    file_bytes = file_storage.read()
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")

    try:
        if filename.endswith(".pdf"):
            if not file_bytes.lstrip().startswith(b"%PDF-"):
                raise ValueError("Invalid PDF file signature.")
            text_parts = []
            with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                if len(doc) > MAX_PDF_PAGES:
                    raise ValueError(f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES} pages).")
                for page in doc:
                    page_text = page.get_text()
                    if page_text:
                        text_parts.append(page_text)
            return "\n".join(text_parts)[:MAX_EXTRACTED_TEXT_CHARS]

        if filename.endswith(".docx"):
            if not file_bytes.startswith(b"PK"):
                raise ValueError("Invalid DOCX archive signature.")
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                infos = zf.infolist()
                if len(infos) > MAX_DOCX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise ValueError("DOCX archive exceeds safe decompression limits.")
            import docx
            doc = docx.Document(io.BytesIO(file_bytes))
            parts = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
                    if row_cells:
                        parts.append(" | ".join(dict.fromkeys(row_cells)))
            return "\n".join(parts)[:MAX_EXTRACTED_TEXT_CHARS]

        # .txt
        if b"\x00" in file_bytes[:8192]:
            raise ValueError("Uploaded text file contains binary content.")
        try:
            return file_bytes.decode("utf-8")[:MAX_EXTRACTED_TEXT_CHARS]
        except UnicodeDecodeError:
            return file_bytes.decode("latin-1", errors="ignore")[:MAX_EXTRACTED_TEXT_CHARS]
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("Failed to parse uploaded file. Ensure it is a valid, uncorrupted PDF, DOCX, or TXT document.") from e


def _extract_candidate_name(lines: list[str], raw_text: str) -> str:
    """Extracts candidate name from leading lines or spaCy NER fallback."""
    ignore_headers = {"resume", "curriculum vitae", "cv", "bio-data", "biodata", "profile"}
    for line in lines[:5]:
        cleaned = re.sub(r"\s+", " ", line).strip(" -|•·:")
        if not cleaned or len(cleaned) > 45:
            continue
        if cleaned.lower() in ignore_headers:
            continue
        if "@" in cleaned or "http" in cleaned.lower() or "linkedin.com" in cleaned.lower() or "github.com" in cleaned.lower():
            continue
        if re.search(r"\d{3,}", cleaned):
            continue
        return cleaned

    if _SPACY_NLP is not None:
        doc = _SPACY_NLP(raw_text[:500])
        for ent in doc.ents:
            if ent.label_ == "PERSON" and 2 <= len(ent.text.strip()) <= 40:
                return ent.text.strip()

    return "Candidate"


def parse_resume_text(text: str) -> dict:
    """Extracts structured metadata, contact details, skills, and readability metrics."""
    cleaned_text = text.strip()
    lines = [line.strip() for line in cleaned_text.splitlines() if line.strip()]

    # 1. Contact Details (non-capturing phone regex so full number is returned)
    emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    phone_matches = re.findall(
        r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\d{5}[-.\s]?\d{5})",
        text,
    )
    phones = [p.strip() for p in phone_matches if len(re.sub(r"\D", "", p)) >= 10]
    linkedin = [
        u.rstrip(".,;/)")
        for u in re.findall(r"linkedin\.com/in/[a-zA-Z0-9_.-]+", text, re.IGNORECASE)
    ]
    github = [
        u.rstrip(".,;/)")
        for u in re.findall(r"github\.com/[a-zA-Z0-9_.-]+", text, re.IGNORECASE)
    ]

    # 2. Extract Candidate Name
    candidate_name = _extract_candidate_name(lines, cleaned_text)

    # 3. Extract Skills present in resume
    found_skills = extract_skills(text)

    # 4. Action Verbs & Metrics
    text_lower = text.lower()
    found_action_verbs = [
        verb for verb in ACTION_VERBS if re.search(r"\b" + re.escape(verb) + r"\b", text_lower)
    ]

    # Strip contact/URL details before counting quantifiable metrics so phone digits aren't miscounted
    metrics_text = re.sub(r"https?://\S+|linkedin\.com/\S+|github\.com/\S+|[a-zA-Z0-9._%+-]+@\S+", " ", text)
    for phone in phones:
        metrics_text = metrics_text.replace(phone, " ")

    metric_tokens = re.findall(
        r"(?:[$₹€£]\s*\d+(?:[.,]\d+)?[kKmMbB]?|\b\d+(?:\.\d+)?(?:%|\+|x|ms|s|k|M|B)\b|\b\d+(?:\.\d+)?%|\b\d{1,3}(?:,\d{3})+\b)",
        metrics_text,
    )
    # Also include meaningful non-year standalone numeric achievements (e.g. "5 microservices", "99.9 uptime")
    standalone_nums = [
        n for n in re.findall(r"\b\d+(?:\.\d+)?\b", metrics_text)
        if not (len(n) == 4 and (n.startswith("19") or n.startswith("20")))
    ]
    metrics_count = max(len(metric_tokens), len(standalone_nums))

    # 5. Readability & Statistics
    words = text.split()
    word_count = len(words)
    bullet_count = (
        text.count("•")
        + text.count("- ")
        + text.count("* ")
        + len(re.findall(r"(?m)^\s*[▪▸◦–]\s+", text))
    )

    return {
        "candidate_name": candidate_name,
        "email": emails[0] if emails else "Not found",
        "phone": phones[0] if phones else "Not found",
        "linkedin": linkedin[0] if linkedin else "Not found",
        "github": github[0] if github else "Not found",
        "word_count": word_count,
        "bullet_count": bullet_count,
        "skills": found_skills,
        "action_verbs": found_action_verbs,
        "metrics_count": metrics_count,
        "raw_text": text,
    }


if __name__ == "__main__":
    sample_text = """
    Shikhar Maurya
    shikhar@example.com | +91 9876543210 | linkedin.com/in/shikhar-maurya | github.com/shikhar-maurya

    EDUCATION
    B.Tech Computer Science & Engineering (Data Science) - 8.5 CGPA
    G. L. Bajaj Institute of Technology & Management (2022 - 2026)

    SKILLS
    Python, SQL, PySpark, Machine Learning, Flask, React, Git, Docker, PostgreSQL, HTML5, CSS3, C++

    PROJECTS
    Career Compass - AI Resume Analyzer
    Developed an AI resume parser using Flask, PyMuPDF, spaCy, and scikit-learn.
    Automated ATS match score computation, increasing parsing efficiency by 40%.
    Engineered SQLite data flow and interactive UI.
    """
    res = parse_resume_text(sample_text)
    print("Parsed Sample Candidate:", res["candidate_name"], "| Phone:", res["phone"])
    print("Skills Found:", res["skills"])
    print("Action Verbs:", res["action_verbs"])
