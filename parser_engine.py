import re
import fitz  # PyMuPDF
import os

# Common tech skill vocabulary for extraction
SKILL_VOCABULARY = [
    "python", "java", "c++", "c", "c#", "javascript", "typescript", "html", "css", "html5", "css3",
    "react", "angular", "vue", "node.js", "express", "flask", "django", "fastapi", "spring boot",
    "sql", "postgresql", "mysql", "sqlite", "mongodb", "redis", "snowflake", "oracle", "elasticsearch",
    "pandas", "numpy", "scikit-learn", "sklearn", "spacy", "nltk", "tensorflow", "pytorch", "keras",
    "opencv", "spark", "hadoop", "pyspark", "kafka", "airflow", "dbt", "bigquery", "redshift",
    "aws", "azure", "gcp", "docker", "kubernetes", "git", "github", "gitlab", "jira", "linux", "bash",
    "ci/cd", "terraform", "ansible", "jenkins", "rest api", "graphql", "microservices", "jwt",
    "data structures", "algorithms", "system design", "machine learning", "deep learning", "nlp",
    "computer vision", "generative ai", "langchain", "transformers", "huggingface", "tableau", "power bi"
]

ACTION_VERBS = [
    "developed", "built", "designed", "implemented", "engineered", "architected", "created",
    "optimized", "improved", "accelerated", "reduced", "increased", "maximized", "deployed",
    "integrated", "lead", "spearheaded", "automated", "managed", "parsed", "analyzed", "trained"
]

def extract_text_from_file(file_storage):
    """Extracts raw text from uploaded file object (PDF, DOCX, or TXT)."""
    filename = file_storage.filename.lower()
    text = ""
    try:
        if filename.endswith(".pdf"):
            doc = fitz.open(stream=file_storage.read(), filetype="pdf")
            for page in doc:
                text += page.get_text() + "\n"
        elif filename.endswith(".docx"):
            try:
                import docx
                doc = docx.Document(file_storage)
                text = "\n".join([p.text for p in doc.paragraphs])
            except ImportError:
                # Fallback simple text decode if python-docx not available
                text = file_storage.read().decode("utf-8", errors="ignore")
        elif filename.endswith(".txt"):
            text = file_storage.read().decode("utf-8", errors="ignore")
        else:
            text = file_storage.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"Error parsing file: {e}")
        text = str(e)
    return text

def parse_resume_text(text):
    """Extracts structured metadata, contact details, skills, and readability metrics."""
    cleaned_text = text.strip()
    lines = [line.strip() for line in cleaned_text.splitlines() if line.strip()]
    
    # 1. Contact Details
    emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    phones = re.findall(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text)
    linkedin = re.findall(r'linkedin\.com/in/[a-zA-Z0-9_-]+', text, re.IGNORECASE)
    github = re.findall(r'github\.com/[a-zA-Z0-9_-]+', text, re.IGNORECASE)
    
    # 2. Extract Candidate Name (usually top line)
    candidate_name = lines[0] if lines else "Candidate"
    if len(candidate_name) > 40 or "@" in candidate_name or "http" in candidate_name:
        candidate_name = "Candidate"
        
    # 3. Extract Skills present in resume
    found_skills = set()
    text_lower = text.lower()
    for skill in SKILL_VOCABULARY:
        # Regex word boundary check
        pattern = r'\b' + re.escape(skill) + r'\b'
        if re.search(pattern, text_lower):
            found_skills.add(skill)
            
    # 4. Action Verbs & Metrics
    found_action_verbs = []
    for verb in ACTION_VERBS:
        if re.search(r'\b' + verb + r'\b', text_lower):
            found_action_verbs.append(verb)
            
    metrics_count = len(re.findall(r'\b\d+(?:%|\+|k|x|M)?\b', text))
    
    # 5. Readability & Statistics
    words = text.split()
    word_count = len(words)
    bullet_count = text.count("•") + text.count("- ") + text.count("* ")
    
    return {
        "candidate_name": candidate_name,
        "email": emails[0] if emails else "Not found",
        "phone": phones[0] if phones else "Not found",
        "linkedin": linkedin[0] if linkedin else "Not found",
        "github": github[0] if github else "Not found",
        "word_count": word_count,
        "bullet_count": bullet_count,
        "skills": sorted(list(found_skills)),
        "action_verbs": found_action_verbs,
        "metrics_count": metrics_count,
        "raw_text": text
    }

if __name__ == "__main__":
    sample_text = """
    Shikhar Maurya
    shikhar@example.com | +91 9876543210 | linkedin.com/in/shikhar-maurya | github.com/shikhar-maurya
    
    EDUCATION
    B.Tech Computer Science & Engineering (Data Science) - 8.5 CGPA
    G. L. Bajaj Institute of Technology & Management (2022 - 2026)
    
    SKILLS
    Python, SQL, PySpark, Machine Learning, Flask, React, Git, Docker, PostgreSQL, HTML5, CSS3
    
    PROJECTS
    Career Compass - AI Resume Analyzer
    Developed an AI resume parser using Flask, PyMuPDF, spaCy, and scikit-learn.
    Automated ATS match score computation, increasing parsing efficiency by 40%.
    Engineered SQLite data flow and interactive Bootstrap UI.
    """
    res = parse_resume_text(sample_text)
    print("Parsed Sample Candidate:", res["candidate_name"])
    print("Skills Found:", res["skills"])
    print("Action Verbs:", res["action_verbs"])
