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

SKILL_CATEGORIES = {
    "programming_languages": [
        "python", "java", "c++", "c", "c#", "javascript", "typescript", "go", "rust",
        "ruby", "kotlin", "swift", "php", "scala", "r", "bash", "sql",
    ],
    "frameworks": [
        "html5", "css3", "react", "angular", "vue", "next.js", "node.js", "express",
        "flask", "django", "fastapi", "spring boot", "redux", "tailwind",
        "pandas", "numpy", "matplotlib", "seaborn", "scikit-learn", "spacy", "nltk",
        "tensorflow", "pytorch", "keras", "opencv", "transformers", "hugging face", "langchain",
    ],
    "databases_cloud": [
        "postgresql", "mysql", "sqlite", "mongodb", "redis", "snowflake", "oracle",
        "elasticsearch", "bigquery", "redshift", "aws", "azure", "gcp",
    ],
    "tools": [
        "git", "github", "gitlab", "jira", "linux", "docker", "kubernetes", "ci/cd",
        "github actions", "terraform", "ansible", "jenkins", "prometheus", "grafana",
        "helm", "argo cd", "tableau", "power bi", "excel", "playwright", "selenium", "figma",
    ],
    "concepts_and_data": [
        "etl", "data warehouse", "data visualization", "statistics", "spark", "hadoop", "pyspark",
        "kafka", "airflow", "dbt", "rest api", "graphql", "microservices", "jwt",
        "data structures", "algorithms", "system design", "object oriented programming",
        "unit testing", "multithreading", "machine learning", "deep learning", "nlp",
        "computer vision", "generative ai", "vector databases", "faiss", "llm fine-tuning",
        "onnx", "cuda",
    ],
}

# Common tech skill vocabulary for extraction (covers all seeded role taxonomies + industry terms)
SKILL_VOCABULARY = [
    skill for group in SKILL_CATEGORIES.values() for skill in group
]

# Reverse index from skill -> canonical category
_SKILL_TO_CATEGORY = {
    skill: category
    for category, group in SKILL_CATEGORIES.items()
    for skill in group
}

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
    "ms excel": ["excel"],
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
    "golang": ["go"],
    "r programming": ["r"],
    "r language": ["r"],
    "rstudio": ["r"],
}

# Ambiguous short tokens matched case-sensitively on standalone delimited tokens to avoid English prose false positives
_CASE_SENSITIVE_SHORT_SKILLS = {"go", "r"}

ACTION_VERBS = [
    "developed", "built", "designed", "implemented", "engineered", "architected", "created",
    "optimized", "improved", "accelerated", "reduced", "increased", "maximized", "deployed",
    "integrated", "led", "lead", "spearheaded", "automated", "managed", "parsed", "analyzed",
    "trained", "launched", "maintained", "scaled", "mentored", "delivered", "collaborated",
    "migrated", "tested", "resolved", "coordinated", "published", "researched", "streamlined",
    "orchestrated", "established", "configured",
]

WEAK_ACTION_PHRASES = [
    "worked on", "helped with", "assisted with", "assisted in", "responsible for",
    "involved in", "participated in", "tasked with", "dealt with", "handled",
]

_SECTION_HEADING_MAP = {
    "summary": (
        "summary", "professional summary", "career summary", "profile", "about me",
        "objective", "career objective",
    ),
    "education": (
        "education", "academic background", "academic qualifications", "educational qualification",
        "educational qualifications", "qualifications", "academics",
    ),
    "experience": (
        "experience", "work experience", "professional experience", "employment history",
        "career history", "work history",
    ),
    "internships": (
        "internship", "internships", "internship experience", "industrial training", "training",
    ),
    "projects": (
        "project", "projects", "key projects", "academic projects", "personal projects",
        "selected projects", "technical projects",
    ),
    "skills": (
        "skills", "technical skills", "core competencies", "technologies", "tech stack",
        "skills & tools", "tools & technologies", "programming languages",
    ),
    "certifications": (
        "certification", "certifications", "licenses & certifications", "courses & certifications",
        "courses", "credentials",
    ),
    "achievements": (
        "achievements", "awards", "honors", "accomplishments", "publications",
    ),
}


def _skill_pattern(term: str) -> str:
    """Builds a boundary-safe regex pattern for tech skills including C++, C#, Node.js, CI/CD."""
    escaped = re.escape(term)
    if term == "c":
        return r"(?<![a-z0-9+#-])c(?![a-z0-9+#-])"
    if term in ("c++", "c#"):
        return r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9+#])"
    return r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"


_COMPILED_SKILL_PATTERNS = {
    skill: (
        re.compile(r"(?<![A-Za-z0-9+#])" + re.escape("R" if skill == "r" else "Go") + r"(?![A-Za-z0-9+#])")
        if skill in _CASE_SENSITIVE_SHORT_SKILLS
        else re.compile(_skill_pattern(skill))
    )
    for skill in SKILL_VOCABULARY
}
_COMPILED_ALIAS_PATTERNS = {
    alias: (re.compile(_skill_pattern(alias)), canonical_list)
    for alias, canonical_list in SKILL_ALIASES.items()
}


def extract_skills(text: str) -> list[str]:
    """Extracts normalized, deduplicated canonical technical skills from text."""
    if not text:
        return []
    found_skills = set()
    text_lower = text.lower()

    for skill, pat in _COMPILED_SKILL_PATTERNS.items():
        haystack = text if skill in _CASE_SENSITIVE_SHORT_SKILLS else text_lower
        if pat.search(haystack):
            found_skills.add(skill)

    for _alias, (pat, canonical_list) in _COMPILED_ALIAS_PATTERNS.items():
        if pat.search(text_lower):
            for canonical in canonical_list:
                found_skills.add(canonical)

    return sorted(found_skills)


def categorize_skills(skills: list[str]) -> dict[str, list[str]]:
    """Groups flat normalized skills into structured categories for reporting."""
    grouped = {cat: [] for cat in SKILL_CATEGORIES}
    for sk in sorted({str(s).lower().strip() for s in (skills or []) if str(s).strip()}):
        cat = _SKILL_TO_CATEGORY.get(sk, "concepts_and_data")
        grouped[cat].append(sk)
    return grouped


MAX_EXTRACTED_TEXT_CHARS = 120000
MAX_PDF_PAGES = 30
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_DOCX_ZIP_ENTRIES = 500


def _extract_pdf_with_diagnostics(file_bytes: bytes) -> dict:
    """Extracts PDF text with reading-order column handling and scanned-PDF detection."""
    if not file_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file signature.")

    text_parts = []
    warnings = []
    multicolumn_detected = False
    image_count = 0
    page_count = 0

    with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        if getattr(doc, "is_encrypted", False):
            try:
                if not doc.authenticate(""):
                    raise ValueError("Uploaded PDF is password-protected or encrypted and cannot be parsed.")
            except ValueError:
                raise
            except Exception as e:
                raise ValueError("Uploaded PDF is password-protected or encrypted and cannot be parsed.") from e

        page_count = len(doc)
        if page_count == 0:
            raise ValueError("Uploaded PDF has no pages.")
        if page_count > MAX_PDF_PAGES:
            raise ValueError(f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES} pages).")

        for page in doc:
            try:
                image_count += len(page.get_images(full=False))
            except Exception:
                pass

            page_width = float(page.rect.width or 612.0)
            blocks = page.get_text("blocks") or []
            text_blocks = [
                b for b in blocks
                if len(b) >= 7 and b[6] == 0 and isinstance(b[4], str) and b[4].strip()
            ]
            if not text_blocks:
                raw_fallback = (page.get_text() or "").strip()
                if raw_fallback:
                    text_parts.append(raw_fallback)
                continue

            # Detect clean two-column layout: left blocks end <= 52% width, right blocks start >= 45% width
            left_cols = []
            right_cols = []
            full_width = []
            for b in text_blocks:
                x0, y0, x1, _y1, txt = float(b[0]), float(b[1]), float(b[2]), float(b[3]), b[4].strip()
                width_ratio = (x1 - x0) / max(page_width, 1.0)
                if width_ratio > 0.58:
                    full_width.append((y0, x0, txt))
                elif x1 <= page_width * 0.53:
                    left_cols.append((y0, x0, txt))
                elif x0 >= page_width * 0.44:
                    right_cols.append((y0, x0, txt))
                else:
                    full_width.append((y0, x0, txt))

            if len(left_cols) >= 2 and len(right_cols) >= 2:
                multicolumn_detected = True
                top_y = min(min(b[0] for b in left_cols), min(b[0] for b in right_cols))
                bottom_y = max(max(b[0] for b in left_cols), max(b[0] for b in right_cols))
                header_blocks = sorted([b for b in full_width if b[0] <= top_y], key=lambda item: (item[0], item[1]))
                mid_blocks = sorted([b for b in full_width if top_y < b[0] < bottom_y], key=lambda item: (item[0], item[1]))
                footer_blocks = sorted([b for b in full_width if b[0] >= bottom_y], key=lambda item: (item[0], item[1]))
                left_sorted = sorted(left_cols, key=lambda item: (item[0], item[1]))
                right_sorted = sorted(right_cols, key=lambda item: (item[0], item[1]))
                ordered = header_blocks + left_sorted + right_sorted + mid_blocks + footer_blocks
                text_parts.append("\n".join(item[2] for item in ordered))
            else:
                ordered = sorted(text_blocks, key=lambda b: (round(float(b[1]), 1), float(b[0])))
                text_parts.append("\n".join(b[4].strip() for b in ordered))

    combined = "\n\n".join(p for p in text_parts if p.strip())[:MAX_EXTRACTED_TEXT_CHARS]
    stripped_len = len(re.sub(r"\s+", "", combined))
    is_scanned_pdf = bool(page_count > 0 and stripped_len < 40 and image_count > 0)
    if is_scanned_pdf:
        raise ValueError(
            "This PDF appears to be scanned or image-based with little selectable text. "
            "OCR is not supported on this server; please upload a text-selectable PDF, DOCX, TXT, or paste your resume text."
        )
    if stripped_len == 0:
        raise ValueError("Uploaded PDF contains no extractable text.")

    if multicolumn_detected:
        warnings.append("Multi-column PDF layout detected; reading order reassembled by column.")
    if page_count > 2:
        warnings.append(f"Multi-page PDF ({page_count} pages) extracted.")

    return {
        "text": combined,
        "page_count": page_count,
        "is_scanned_pdf": False,
        "has_multicolumn_layout": multicolumn_detected,
        "extraction_method": "pymupdf_layout_blocks",
        "warnings": warnings,
        "ocr_supported": False,
    }


def _extract_docx_with_diagnostics(file_bytes: bytes) -> dict:
    """Extracts DOCX body paragraphs, tables, and headers/footers with ZIP safety checks."""
    if not file_bytes.startswith(b"PK"):
        raise ValueError("Invalid DOCX archive signature.")
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_DOCX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ValueError("DOCX archive exceeds safe decompression limits.")
    except zipfile.BadZipFile as e:
        raise ValueError("Uploaded DOCX file is corrupted or not a valid ZIP archive.") from e

    import docx
    doc = docx.Document(io.BytesIO(file_bytes))
    parts = []
    seen_hf = set()

    # Extract headers/footers cleanly first (often hold candidate name and contact links)
    for sec in doc.sections:
        for container in (sec.header, sec.footer):
            if not container:
                continue
            for p in container.paragraphs:
                txt = (p.text or "").strip()
                if txt and txt not in seen_hf:
                    seen_hf.add(txt)
                    parts.append(txt)
            for table in container.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                    line = " | ".join(dict.fromkeys(cells))
                    if line and line not in seen_hf:
                        seen_hf.add(line)
                        parts.append(line)

    for p in doc.paragraphs:
        if p.text and p.text.strip():
            parts.append(p.text.strip())

    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(dict.fromkeys(row_cells)))

    combined = "\n".join(parts)[:MAX_EXTRACTED_TEXT_CHARS]
    if not combined.strip():
        raise ValueError("Uploaded DOCX file contains no readable text.")

    return {
        "text": combined,
        "page_count": 1,
        "is_scanned_pdf": False,
        "has_multicolumn_layout": False,
        "extraction_method": "python_docx_structured",
        "warnings": [],
        "ocr_supported": False,
    }


def inspect_and_extract_file(file_storage) -> dict:
    """Safely validates and extracts text plus diagnostic metadata from PDF, DOCX, or TXT."""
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
            result = _extract_pdf_with_diagnostics(file_bytes)
            result["byte_size"] = len(file_bytes)
            return result

        if filename.endswith(".docx"):
            result = _extract_docx_with_diagnostics(file_bytes)
            result["byte_size"] = len(file_bytes)
            return result

        # .txt
        if b"\x00" in file_bytes[:8192]:
            raise ValueError("Uploaded text file contains binary content.")
        try:
            txt = file_bytes.decode("utf-8")[:MAX_EXTRACTED_TEXT_CHARS]
        except UnicodeDecodeError:
            txt = file_bytes.decode("latin-1", errors="ignore")[:MAX_EXTRACTED_TEXT_CHARS]
        if not txt.strip():
            raise ValueError("Uploaded text file is empty.")
        return {
            "text": txt,
            "page_count": 1,
            "is_scanned_pdf": False,
            "has_multicolumn_layout": False,
            "extraction_method": "plain_text",
            "warnings": [],
            "ocr_supported": False,
            "byte_size": len(file_bytes),
        }
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("Failed to parse uploaded file. Ensure it is a valid, uncorrupted PDF, DOCX, or TXT document.") from e


def extract_text_from_file(file_storage) -> str:
    """Backward-compatible wrapper returning extracted raw text string."""
    return inspect_and_extract_file(file_storage)["text"]


def _detect_sections(lines: list[str]) -> dict[str, list[str]]:
    """Segments normalized resume lines into canonical section buckets."""
    sections = {"header": []}
    current = "header"

    alias_lookup = {}
    for canonical, aliases in _SECTION_HEADING_MAP.items():
        for a in aliases:
            alias_lookup[a] = canonical

    for raw_line in lines:
        cleaned = re.sub(r"[:\-–—|_•*]+$", "", raw_line.strip()).strip()
        low = re.sub(r"\s+", " ", cleaned.lower()).strip()
        # Only recognize concise heading lines (< 6 words and no sentences/periods)
        if len(low.split()) <= 5 and "." not in low and "@" not in low:
            matched_sec = alias_lookup.get(low)
            if matched_sec:
                current = matched_sec
                sections.setdefault(current, [])
                continue
        sections.setdefault(current, []).append(raw_line)
    return sections


def _extract_candidate_name(lines: list[str], raw_text: str) -> str:
    """Extracts candidate name conservatively from leading lines or spaCy NER fallback."""
    ignore_headers = {
        "resume", "curriculum vitae", "cv", "bio-data", "biodata", "profile",
        "education", "experience", "skills", "projects", "summary", "objective",
    }
    degree_tokens = ("b.tech", "b.e.", "m.tech", "mca", "bachelor", "master", "university", "institute")
    for line in lines[:5]:
        cleaned = re.sub(r"\s+", " ", line).strip(" -|•·:")
        low = cleaned.lower()
        if not cleaned or len(cleaned) > 45:
            continue
        if low in ignore_headers or any(dt in low for dt in degree_tokens):
            continue
        if "@" in cleaned or "http" in low or "linkedin.com" in low or "github.com" in low:
            continue
        if re.search(r"\d{3,}", cleaned):
            continue
        return cleaned

    if _SPACY_NLP is not None:
        doc = _SPACY_NLP(raw_text[:500])
        for ent in doc.ents:
            if ent.label_ == "PERSON" and 2 <= len(ent.text.strip()) <= 40:
                cand = ent.text.strip()
                if not any(dt in cand.lower() for dt in degree_tokens):
                    return cand

    return "Candidate"


_DEGREE_RE = re.compile(
    r"\b(?:b\.?\s*tech|b\.?\s*e\.?|b\.?\s*sc\.?|bca|bba|b\.?\s*com|m\.?\s*tech|m\.?\s*e\.?|m\.?\s*sc\.?|mca|mba|ph\.?\s*d|"
    r"bachelor(?:\s+of\s+(?:technology|engineering|science|computer\s+applications))?|"
    r"master(?:\s+of\s+(?:technology|engineering|science|computer\s+applications|business\s+administration))?|diploma)\b[^;\n]*",
    re.IGNORECASE,
)
_COLLEGE_RE = re.compile(
    r"\b(?:university|institute\s+of\s+technology|institute|college|iit\b|nit\b|iiit\b|bits\b|school\s+of\s+engineering|polytechnic|academy)\b",
    re.IGNORECASE,
)
_GPA_RE = re.compile(r"\b(\d+(?:\.\d{1,2})?\s*(?:/\s*10(?:\.0)?|/\s*4(?:\.0)?|cgpa|gpa|%))", re.IGNORECASE)
_GRAD_RANGE_RE = re.compile(r"\b(199\d|20[0-3]\d)\s*[-–to]+\s*(20[0-3]\d|present|expected|current)\b", re.IGNORECASE)
_EXPLICIT_GRAD_RE = re.compile(
    r"(?:class\s+of|graduat(?:ion|ing|ed)(?:\s+(?:year|in|on))?|expected(?:\s+graduation)?|pass[\s-]?out(?:\s+year)?|batch\s+of)\s*[:\-]?\s*(?:[A-Za-z]{3,9}\s+)?\b(20[1-3]\d)\b",
    re.IGNORECASE,
)


def _extract_education_details(sections: dict[str, list[str]], full_text: str) -> dict:
    """Extracts structured education records, degree, college, and explicit graduation year without fabrication."""
    edu_lines = sections.get("education") or []
    search_lines = edu_lines if edu_lines else [
        ln.strip() for ln in full_text.splitlines()
        if _DEGREE_RE.search(ln) or _COLLEGE_RE.search(ln)
    ]

    degrees = []
    colleges = []
    grad_years = []
    entries = []
    current_entry = {}

    for line in search_lines:
        deg_m = _DEGREE_RE.search(line)
        col_m = _COLLEGE_RE.search(line)
        rng_m = _GRAD_RANGE_RE.search(line)
        exp_m = _EXPLICIT_GRAD_RE.search(line)
        gpa_m = _GPA_RE.search(line)

        if deg_m:
            deg_str = re.sub(r"\s*[-–|(].*$", "", deg_m.group(0)).strip(" ,;:-")
            if deg_str and deg_str not in degrees:
                degrees.append(deg_str)
            current_entry.setdefault("degree", deg_str)

        if col_m:
            col_clean = re.sub(r"\(\s*(?:19|20)\d{2}.*?\)", "", line).strip(" ,;:-•")
            col_clean = re.sub(r"[-–|,]\s*(?:19|20)\d{2}.*$", "", col_clean).strip(" ,;:-")
            if col_clean and col_clean not in colleges and len(col_clean) <= 120:
                colleges.append(col_clean)
            current_entry.setdefault("college", col_clean)

        yr_found = None
        if exp_m:
            yr_found = int(exp_m.group(1))
        elif rng_m and rng_m.group(2).isdigit():
            yr_found = int(rng_m.group(2))
        elif edu_lines and (deg_m or col_m):
            # Single graduation year at the end of a degree/college line in Education section
            yrs = [int(y) for y in re.findall(r"\b(20[1-3]\d)\b", line)]
            if yrs:
                yr_found = max(yrs)

        if yr_found and 2010 <= yr_found <= 2035:
            grad_years.append(yr_found)
            current_entry["graduation_year"] = yr_found

        if gpa_m:
            current_entry["grade"] = gpa_m.group(1).strip()

        if current_entry and (len(current_entry) >= 2 or (deg_m and col_m)):
            entries.append(current_entry)
            current_entry = {}

    if current_entry:
        entries.append(current_entry)

    return {
        "has_education": bool(edu_lines or degrees or colleges),
        "degree": degrees[0] if degrees else None,
        "college": colleges[0] if colleges else None,
        "graduation_year": grad_years[-1] if grad_years else None,
        "entries": entries[:5],
    }


_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[•▪▸◦–\-*]|\d+[.)])\s+")


def _segment_role_or_project_items(lines: list[str], allow_unbulleted_titles: bool = True) -> list[dict]:
    """Groups title lines and subsequent bullets into structured project/experience items."""
    items = []
    current = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        is_bullet = bool(_BULLET_PREFIX_RE.match(line))
        clean_line = _BULLET_PREFIX_RE.sub("", line).strip()

        if not is_bullet and allow_unbulleted_titles and len(clean_line) <= 110 and not clean_line.endswith("."):
            if current and (current["bullets"] or current["title"]):
                items.append(current)
            current = {
                "title": clean_line,
                "bullets": [],
                "skills": extract_skills(clean_line),
                "has_metrics": bool(re.search(r"\b\d+(?:\.\d+)?(?:%|\+|x|k|M)\b", clean_line, re.IGNORECASE)),
            }
        else:
            if current is None:
                current = {"title": "Untitled Entry", "bullets": [], "skills": [], "has_metrics": False}
            current["bullets"].append(clean_line)
            current["skills"] = sorted(set(current["skills"]).union(extract_skills(clean_line)))
            if re.search(r"\b\d+(?:\.\d+)?(?:%|\+|x|k|M|ms|records|users|requests)\b", clean_line, re.IGNORECASE):
                current["has_metrics"] = True

    if current and (current["title"] != "Untitled Entry" or current["bullets"]):
        items.append(current)
    return items[:12]


def _extract_experience_and_projects(sections: dict[str, list[str]]) -> dict:
    """Separates parsed projects, internship experience, and full-time work experience cleanly."""
    projects = _segment_role_or_project_items(sections.get("projects") or [])
    intern_lines = sections.get("internships") or []
    exp_lines = sections.get("experience") or []

    internships = _segment_role_or_project_items(intern_lines)
    work_experience = []
    for item in _segment_role_or_project_items(exp_lines):
        low_title = item["title"].lower()
        if any(k in low_title for k in ("intern", "internship", "trainee", "apprentice")):
            internships.append(item)
        else:
            work_experience.append(item)

    certs_raw = sections.get("certifications") or []
    certifications = [
        _BULLET_PREFIX_RE.sub("", c.strip()).strip()
        for c in certs_raw
        if c.strip() and len(c.strip()) >= 4
    ][:15]

    return {
        "projects": projects,
        "internship_experience": internships,
        "work_experience": work_experience,
        "certifications": certifications,
    }


def _detect_repetition(lines: list[str]) -> list[str]:
    """Detects duplicated bullets/lines or repeated identical bullet openers without false flags."""
    seen_bullets = {}
    opener_counts = {}
    issues = []

    for line in lines:
        stripped = line.strip()
        if not _BULLET_PREFIX_RE.match(stripped):
            continue
        norm = re.sub(r"\s+", " ", _BULLET_PREFIX_RE.sub("", stripped).lower()).strip()
        if len(norm) < 12:
            continue
        seen_bullets[norm] = seen_bullets.get(norm, 0) + 1
        words = norm.split()
        if len(words) >= 2:
            opener = f"{words[0]} {words[1]}"
            opener_counts[opener] = opener_counts.get(opener, 0) + 1

    for txt, cnt in seen_bullets.items():
        if cnt >= 2:
            issues.append(f"Duplicate bullet text: '{txt[:60]}'")
    for op, cnt in opener_counts.items():
        if cnt >= 3:
            issues.append(f"Repeated bullet opener '{op}' ({cnt}x)")
    return issues[:6]


def parse_resume_text(text: str, extraction_info: dict = None) -> dict:
    """Extracts structured contact info, education, skills, projects, experience, and diagnostics."""
    cleaned_text = (text or "").strip()
    lines = [line.strip() for line in cleaned_text.splitlines() if line.strip()]

    # 1. Contact Details (non-capturing phone regex so full number is returned cleanly)
    emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", cleaned_text)
    phone_matches = re.findall(
        r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\d{5}[-.\s]?\d{5})",
        cleaned_text,
    )
    phones = [p.strip() for p in phone_matches if len(re.sub(r"\D", "", p)) >= 10]
    linkedin = [
        u.rstrip(".,;/)")
        for u in re.findall(r"linkedin\.com/in/[a-zA-Z0-9_.-]+", cleaned_text, re.IGNORECASE)
    ]
    github = [
        u.rstrip(".,;/)")
        for u in re.findall(r"github\.com/[a-zA-Z0-9_.-]+", cleaned_text, re.IGNORECASE)
    ]

    # 2. Extract Candidate Name
    candidate_name = _extract_candidate_name(lines, cleaned_text)

    # 3. Section Segmentation & Structured Entities
    sections = _detect_sections(lines)
    detected_section_names = sorted(k for k, v in sections.items() if k != "header" and v)
    education = _extract_education_details(sections, cleaned_text)
    exp_proj = _extract_experience_and_projects(sections)

    # 4. Skills Normalization & Categorization
    found_skills = extract_skills(cleaned_text)
    skill_categories = categorize_skills(found_skills)

    # 5. Action Verbs, Weak Verbs, Metrics & Repetition
    text_lower = cleaned_text.lower()
    found_action_verbs = [
        verb for verb in ACTION_VERBS if re.search(r"\b" + re.escape(verb) + r"\b", text_lower)
    ]
    found_weak_verbs = [
        phrase for phrase in WEAK_ACTION_PHRASES if re.search(r"\b" + re.escape(phrase) + r"\b", text_lower)
    ]

    metrics_text = re.sub(r"https?://\S+|linkedin\.com/\S+|github\.com/\S+|[a-zA-Z0-9._%+-]+@\S+", " ", cleaned_text)
    for phone in phones:
        metrics_text = metrics_text.replace(phone, " ")

    metric_tokens = re.findall(
        r"(?:[$₹€£]\s*\d+(?:[.,]\d+)?[kKmMbB]?|\b\d+(?:\.\d+)?(?:%|\+|x|ms|s|k|M|B)\b|\b\d+(?:\.\d+)?%|\b\d{1,3}(?:,\d{3})+\b)",
        metrics_text,
    )
    standalone_nums = [
        n for n in re.findall(r"\b\d+(?:\.\d+)?\b", metrics_text)
        if not (len(n) == 4 and (n.startswith("19") or n.startswith("20")))
    ]
    metrics_count = max(len(metric_tokens), len(standalone_nums))

    repeated_issues = _detect_repetition(lines)

    missing_sections = []
    if not detected_section_names or "skills" not in detected_section_names and not found_skills:
        missing_sections.append("Skills")
    if not education["has_education"]:
        missing_sections.append("Education")
    if not exp_proj["projects"] and not exp_proj["internship_experience"] and not exp_proj["work_experience"]:
        missing_sections.append("Projects / Experience")

    # 6. Readability & Statistics
    words = cleaned_text.split()
    word_count = len(words)
    bullet_count = (
        cleaned_text.count("•")
        + cleaned_text.count("- ")
        + cleaned_text.count("* ")
        + len(re.findall(r"(?m)^\s*[▪▸◦–]\s+", cleaned_text))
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
        "skill_categories": skill_categories,
        "education": education,
        "degree": education["degree"],
        "college": education["college"],
        "graduation_year": education["graduation_year"],
        "projects": exp_proj["projects"],
        "internship_experience": exp_proj["internship_experience"],
        "work_experience": exp_proj["work_experience"],
        "certifications": exp_proj["certifications"],
        "sections_detected": detected_section_names,
        "missing_sections": missing_sections,
        "action_verbs": found_action_verbs,
        "weak_verbs": found_weak_verbs,
        "repeated_content": repeated_issues,
        "metrics_count": metrics_count,
        "extraction_provenance": {
            "explicitly_extracted": [
                "contact_details", "normalized_skills", "education",
                "projects", "experience", "certifications",
            ],
            "note": "All contact, education, skill, project, and experience fields are parsed directly from resume text without fabrication.",
        },
        "extraction_diagnostics": extraction_info or {
            "page_count": 1,
            "is_scanned_pdf": False,
            "has_multicolumn_layout": False,
            "extraction_method": "plain_text",
            "warnings": [],
            "ocr_supported": False,
        },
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
