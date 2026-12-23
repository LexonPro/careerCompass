import json
import os
import re

import parser_engine
from train_kaggle_model import clean_text

try:
    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
CLASSIFIER_PATH = os.path.join(MODELS_DIR, "role_classifier.joblib")
VECTORIZER_PATH = os.path.join(MODELS_DIR, "tfidf_vectorizer.joblib")
SKILL_VOCAB_PATH = os.path.join(MODELS_DIR, "skill_vocab.json")

# Load trained ML artifacts if available
ML_CLASSIFIER = None
ML_VECTORIZER = None
ML_SKILL_VOCAB = {}

if SKLEARN_AVAILABLE and os.path.exists(CLASSIFIER_PATH) and os.path.exists(VECTORIZER_PATH):
    try:
        ML_CLASSIFIER = joblib.load(CLASSIFIER_PATH)
        ML_VECTORIZER = joblib.load(VECTORIZER_PATH)
        if os.path.exists(SKILL_VOCAB_PATH):
            with open(SKILL_VOCAB_PATH, "r", encoding="utf-8") as f:
                ML_SKILL_VOCAB = json.load(f)
        print("ML Models loaded successfully!")
    except Exception:
        print("Notice: Could not load ML model artifacts cleanly.")


def predict_role_ml(resume_text: str) -> dict:
    """Predicts candidate job role probability distribution using trained ML model (inferred signal)."""
    if not ML_CLASSIFIER or not ML_VECTORIZER or not (resume_text or "").strip():
        return {"predicted_role": "Unknown", "confidence": 0.0, "probabilities": {}}

    try:
        cleaned = clean_text(resume_text)
        if not cleaned:
            return {"predicted_role": "Unknown", "confidence": 0.0, "probabilities": {}}
        text_vector = ML_VECTORIZER.transform([cleaned])
        probs = ML_CLASSIFIER.predict_proba(text_vector)[0]
        classes = ML_CLASSIFIER.classes_

        prob_dict = {str(classes[i]): round(float(probs[i]) * 100, 1) for i in range(len(classes))}
        best_idx = probs.argmax()
        predicted_role = str(classes[best_idx])
        confidence = round(float(probs[best_idx]) * 100, 1)

        return {
            "predicted_role": predicted_role,
            "confidence": confidence,
            "probabilities": prob_dict,
        }
    except Exception:
        return {"predicted_role": "Unknown", "confidence": 0.0, "probabilities": {}}


def compute_tfidf_similarity(resume_text: str, target_text: str) -> float:
    """Computes cosine similarity between resume text and target JD/role text."""
    if not (resume_text or "").strip() or not (target_text or "").strip():
        return 0.0

    cleaned_resume = clean_text(resume_text)
    cleaned_target = clean_text(target_text)
    if not cleaned_resume or not cleaned_target:
        return 0.0

    ml_sim = None
    pair_sim = None

    if ML_VECTORIZER:
        try:
            vecs = ML_VECTORIZER.transform([cleaned_resume, cleaned_target])
            ml_sim = float(cosine_similarity(vecs[0:1], vecs[1:2])[0][0])
        except Exception:
            ml_sim = None

    if SKLEARN_AVAILABLE:
        try:
            vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
            matrix = vectorizer.fit_transform([cleaned_resume, cleaned_target])
            pair_sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
        except Exception:
            pair_sim = None

    if ml_sim is not None and pair_sim is not None:
        return round((ml_sim * 0.6) + (pair_sim * 0.4), 4)
    if ml_sim is not None:
        return round(ml_sim, 4)
    if pair_sim is not None:
        return round(pair_sim, 4)

    words_res = set(re.findall(r"\w+", cleaned_resume))
    words_tar = set(re.findall(r"\w+", cleaned_target))
    if not words_tar:
        return 0.0
    intersection = words_res.intersection(words_tar)
    return round(len(intersection) / float(len(words_tar)), 4)


def _score_resume_structure(parsed_resume: dict) -> tuple[float, list[str], dict]:
    """Scores contact info, essential section presence, and balanced length on a strict 0-100 rubric."""
    score = 0.0
    missing_info = []

    has_email = parsed_resume.get("email") not in (None, "", "Not found")
    has_phone = parsed_resume.get("phone") not in (None, "", "Not found")
    has_links = any(parsed_resume.get(k) not in (None, "", "Not found") for k in ("github", "linkedin"))

    if has_email:
        score += 15.0
    else:
        missing_info.append("Email address missing")
    if has_phone:
        score += 10.0
    else:
        missing_info.append("Phone number missing")
    if has_links:
        score += 10.0
    else:
        missing_info.append("GitHub or LinkedIn profile link missing")

    sections = set(parsed_resume.get("sections_detected") or [])
    edu = parsed_resume.get("education") or {}
    has_skills_sec = ("skills" in sections) or bool(parsed_resume.get("skills"))
    has_edu_sec = bool(edu.get("has_education"))
    has_exp_or_proj = bool(
        parsed_resume.get("projects")
        or parsed_resume.get("internship_experience")
        or parsed_resume.get("work_experience")
        or ("projects" in sections)
        or ("experience" in sections)
        or ("internships" in sections)
    )

    if has_skills_sec:
        score += 15.0
    else:
        missing_info.append("Technical skills section or skills missing")
    if has_edu_sec:
        score += 15.0
        if not edu.get("degree") or not edu.get("graduation_year"):
            missing_info.append("Education degree or graduation year incomplete")
    else:
        missing_info.append("Education section missing")
    if has_exp_or_proj:
        score += 20.0
    else:
        missing_info.append("Projects or work/internship experience section missing")

    word_count = int(parsed_resume.get("word_count") or 0)
    if 300 <= word_count <= 850:
        score += 15.0
    elif 180 <= word_count < 300 or 850 < word_count <= 1150:
        score += 8.0

    breakdown = {
        "has_email": has_email,
        "has_phone": has_phone,
        "has_profile_links": has_links,
        "has_skills_section": has_skills_sec,
        "has_education_section": has_edu_sec,
        "has_projects_or_experience": has_exp_or_proj,
        "word_count": word_count,
    }
    return round(min(score, 100.0), 1), missing_info, breakdown


def _score_project_and_experience(parsed_resume: dict, target_skills: set[str]) -> tuple[float, dict]:
    """Evaluates depth, target skill alignment, metrics, and verbs in projects/experience (strict 0-100)."""
    projects = parsed_resume.get("projects") or []
    internships = parsed_resume.get("internship_experience") or []
    work_exp = parsed_resume.get("work_experience") or []
    all_entries = projects + internships + work_exp

    entry_count = len(all_entries)
    score = 0.0
    if entry_count >= 2:
        score += 35.0
    elif entry_count == 1:
        score += 20.0

    evidenced_skills = set()
    weak_projects = []
    for proj in projects:
        evidenced_skills.update(proj.get("skills") or [])
        if not proj.get("bullets") or (not proj.get("skills") and not proj.get("has_metrics")):
            weak_projects.append(proj.get("title") or "Untitled project")
    for exp in internships + work_exp:
        evidenced_skills.update(exp.get("skills") or [])

    relevant_evidenced = evidenced_skills & target_skills if target_skills else evidenced_skills
    if len(relevant_evidenced) >= 3:
        score += 25.0
    elif len(relevant_evidenced) >= 1:
        score += 15.0

    metrics_count = int(parsed_resume.get("metrics_count") or 0)
    if metrics_count >= 3:
        score += 25.0
    elif metrics_count >= 1:
        score += 15.0

    action_verb_count = len(parsed_resume.get("action_verbs") or [])
    if action_verb_count >= 4:
        score += 15.0
    elif action_verb_count >= 1:
        score += 8.0

    return round(min(score, 100.0), 1), {
        "project_count": len(projects),
        "internship_count": len(internships),
        "work_experience_count": len(work_exp),
        "weak_projects": weak_projects,
        "metrics_count": metrics_count,
        "action_verb_count": action_verb_count,
        "relevant_evidenced_skills": sorted(relevant_evidenced),
    }


def _score_readability(parsed_resume: dict) -> tuple[float, dict]:
    """Evaluates scannability: bullet structure, strong vs weak verbs, and non-repetition (0-100)."""
    bullet_count = int(parsed_resume.get("bullet_count") or 0)
    weak_verbs = parsed_resume.get("weak_verbs") or []
    repeated = parsed_resume.get("repeated_content") or []

    score = 0.0
    if bullet_count >= 6:
        score += 40.0
    elif bullet_count >= 3:
        score += 25.0
    elif bullet_count >= 1:
        score += 12.0

    if len(weak_verbs) == 0 and len(parsed_resume.get("action_verbs") or []) >= 1:
        score += 30.0
    elif len(weak_verbs) <= 2:
        score += 18.0
    else:
        score += 5.0

    if len(repeated) == 0:
        score += 30.0
    elif len(repeated) == 1:
        score += 15.0

    return round(min(score, 100.0), 1), {
        "bullet_count": bullet_count,
        "weak_verb_phrases": weak_verbs,
        "repeated_content_flags": repeated,
    }


def evaluate_resume_ats(parsed_resume: dict, role_taxonomy: dict, custom_jd: str = "") -> dict:
    """
    Transparent, uninflated ATS & Resume Quality evaluation separating:
    1. Job/Role Compatibility (`ats_score` / `job_compatibility_score`)
    2. Overall Resume Quality (`readiness_score` / `resume_quality_score`)
    with clear component breakdowns and zero arbitrary score multipliers.
    """
    resume_skills = set(parsed_resume.get("skills") or [])
    core_skills = set(role_taxonomy.get("core_skills") or [])
    optional_skills = set(role_taxonomy.get("optional_skills") or [])

    # 1. Inferred ML role classification (kept distinct from extracted resume facts)
    ml_prediction = predict_role_ml(parsed_resume.get("raw_text") or "")

    # 2. Skill Gap Analysis
    acquired_core = sorted(resume_skills.intersection(core_skills))
    missing_core = sorted(core_skills.difference(resume_skills))
    acquired_optional = sorted(resume_skills.intersection(optional_skills))
    missing_optional = sorted(optional_skills.difference(resume_skills))

    custom_jd = (custom_jd or "").strip()
    jd_skills = set(parser_engine.extract_skills(custom_jd)) if custom_jd else set()
    jd_matched = sorted(resume_skills.intersection(jd_skills))
    jd_missing = sorted(jd_skills.difference(resume_skills))

    # 3. Component 1: Technical Skill Alignment (0 - 100)
    core_coverage = len(acquired_core) / max(len(core_skills), 1)
    optional_coverage = (len(acquired_optional) / len(optional_skills)) if optional_skills else 0.0
    if optional_skills:
        tech_score = round(((core_coverage * 0.80) + (optional_coverage * 0.20)) * 100.0, 1)
    else:
        tech_score = round(core_coverage * 100.0, 1)

    # 4. Component 2: Job-Description / Corpus Relevance (0 - 100)
    target_corpus = (
        f"{role_taxonomy.get('role_name', '')} {role_taxonomy.get('description', '')} "
        f"{' '.join(role_taxonomy.get('core_skills', []))} "
        f"{' '.join(role_taxonomy.get('optional_skills', []))} {custom_jd}"
    )
    tfidf_sim = compute_tfidf_similarity(parsed_resume.get("raw_text") or "", target_corpus)
    if custom_jd:
        jd_tfidf = compute_tfidf_similarity(parsed_resume.get("raw_text") or "", custom_jd)
        normalized_jd_tfidf = min(jd_tfidf / 0.45, 1.0)
        if jd_skills:
            jd_cov = len(jd_matched) / len(jd_skills)
            jd_relevance_score = round(((jd_cov * 0.70) + (normalized_jd_tfidf * 0.30)) * 100.0, 1)
        else:
            jd_relevance_score = round(normalized_jd_tfidf * 100.0, 1)
    else:
        jd_relevance_score = round(min(tfidf_sim / 0.45, 1.0) * 100.0, 1)

    # 5. Components 3, 4, 5, 6
    structure_score, missing_info, struct_detail = _score_resume_structure(parsed_resume)
    target_skill_union = (core_skills | jd_skills) if jd_skills else core_skills
    proj_exp_score, proj_exp_detail = _score_project_and_experience(parsed_resume, target_skill_union)
    readability_score, read_detail = _score_readability(parsed_resume)

    # Composite Job Compatibility Score (no fake multiplier, no floor clamp)
    if custom_jd:
        weights = {"jd_relevance": 0.38, "technical_skill_alignment": 0.32, "project_and_experience": 0.20, "resume_structure": 0.10}
        job_compatibility_score = round(
            (jd_relevance_score * 0.38)
            + (tech_score * 0.32)
            + (proj_exp_score * 0.20)
            + (structure_score * 0.10),
            1,
        )
        compat_formula = (
            "0.38 * JD Relevance + 0.32 * Technical Skill Alignment + "
            "0.20 * Project & Experience Relevance + 0.10 * Resume Structure"
        )
    else:
        weights = {"technical_skill_alignment": 0.45, "jd_relevance": 0.25, "project_and_experience": 0.20, "resume_structure": 0.10}
        job_compatibility_score = round(
            (tech_score * 0.45)
            + (jd_relevance_score * 0.25)
            + (proj_exp_score * 0.20)
            + (structure_score * 0.10),
            1,
        )
        compat_formula = (
            "0.45 * Technical Skill Alignment + 0.25 * Role Relevance (TF-IDF) + "
            "0.20 * Project & Experience Relevance + 0.10 * Resume Structure"
        )

    # Composite Overall Resume Quality / Readiness Score (role-agnostic + readiness signals)
    resume_quality_score = round(
        (tech_score * 0.30)
        + (proj_exp_score * 0.25)
        + (structure_score * 0.25)
        + (readability_score * 0.20),
        1,
    )
    quality_formula = (
        "0.30 * Technical Skill Alignment + 0.25 * Project & Experience Relevance + "
        "0.25 * Resume Structure + 0.20 * Readability & Formatting"
    )

    ats_score = job_compatibility_score
    readiness_score = resume_quality_score

    # 6. Actionable, factual improvement feedback (zero invented claims)
    enhancements = []
    if parsed_resume.get("email") == "Not found" or parsed_resume.get("phone") == "Not found":
        enhancements.append("Include a clearly formatted email address and phone number in the header so recruiters and parsers can contact you.")
    if not parsed_resume.get("github") or parsed_resume.get("github") == "Not found" or not parsed_resume.get("linkedin") or parsed_resume.get("linkedin") == "Not found":
        enhancements.append("Include direct clickable links to your GitHub and LinkedIn profiles in the contact header.")

    edu = parsed_resume.get("education") or {}
    if not edu.get("has_education"):
        enhancements.append("Add a clearly labeled EDUCATION section containing your degree, institution name, and graduation year.")
    elif not edu.get("degree") or not edu.get("college") or not edu.get("graduation_year"):
        enhancements.append("Complete your Education entry with explicit degree, college/university name, and graduation year.")

    word_count = int(parsed_resume.get("word_count") or 0)
    if word_count < 200:
        enhancements.append(f"Expand your technical projects and experience details (currently {word_count} words; 300-850 words provides stronger context).")
    elif word_count > 1000:
        enhancements.append(f"Condense verbose descriptions to keep focus high (currently {word_count} words; aim for 300-850 concise words).")

    if not parsed_resume.get("projects") and not parsed_resume.get("internship_experience") and not parsed_resume.get("work_experience"):
        enhancements.append("Add dedicated PROJECTS or EXPERIENCE sections describing technical implementations you built.")
    elif proj_exp_detail["weak_projects"]:
        enhancements.append(f"Strengthen project descriptions for {', '.join(proj_exp_detail['weak_projects'][:2])} with specific technologies used and measurable engineering outcomes.")

    if len(parsed_resume.get("action_verbs") or []) < 3:
        enhancements.append("Start bullet points with strong technical action verbs (e.g., Developed, Engineered, Optimized, Architected).")
    if parsed_resume.get("weak_verbs"):
        enhancements.append(f"Replace passive phrases ({', '.join(parsed_resume['weak_verbs'][:3])}) with direct action verbs.")
    if int(parsed_resume.get("metrics_count") or 0) < 2:
        enhancements.append("Add real measurable outcomes where applicable (e.g., latency reduction %, dataset size, test coverage, or throughput).")
    if parsed_resume.get("repeated_content"):
        enhancements.append(f"Eliminate repetitive bullet phrasing: {parsed_resume['repeated_content'][0]}.")
    if int(parsed_resume.get("bullet_count") or 0) < 4:
        enhancements.append("Structure project and experience details with concise bullet points rather than dense paragraphs.")
    if jd_missing:
        enhancements.append(f"Address missing skills requested in the job description: {', '.join(jd_missing[:6])}.")
    if missing_core:
        enhancements.append(f"Bridge core skills for {role_taxonomy.get('role_name', 'this role')}: {', '.join(missing_core[:5])}.")
    if parsed_resume.get("missing_sections"):
        enhancements.append(f"Include clear section headers for: {', '.join(parsed_resume['missing_sections'])}.")

    boost_keywords = list(dict.fromkeys(jd_missing + missing_core + missing_optional))

    return {
        "ats_score": ats_score,
        "readiness_score": readiness_score,
        "job_compatibility_score": job_compatibility_score,
        "resume_quality_score": resume_quality_score,
        "ml_prediction": ml_prediction,
        "scorecard": {
            "technical_alignment": tech_score,
            "ats_readability": readability_score,
            "impact_metrics": proj_exp_score,
            "structure_formatting": structure_score,
        },
        "score_breakdown": {
            "technical_skill_alignment": {
                "score": tech_score,
                "weight": weights["technical_skill_alignment"],
                "detail": f"Matched {len(acquired_core)}/{max(len(core_skills), 1)} core skills and {len(acquired_optional)}/{len(optional_skills)} optional skills.",
            },
            "job_description_relevance": {
                "score": jd_relevance_score,
                "weight": weights["jd_relevance"],
                "detail": (
                    f"Matched {len(jd_matched)}/{len(jd_skills)} custom JD skills with TF-IDF similarity {tfidf_sim}."
                    if custom_jd and jd_skills
                    else f"TF-IDF text alignment against target benchmark: {tfidf_sim}."
                ),
            },
            "resume_structure": {
                "score": structure_score,
                "weight": weights["resume_structure"],
                "detail": struct_detail,
            },
            "project_and_experience_relevance": {
                "score": proj_exp_score,
                "weight": weights["project_and_experience"],
                "detail": proj_exp_detail,
            },
            "readability_and_formatting": {
                "score": readability_score,
                "weight": 0.20,
                "detail": read_detail,
            },
            "important_missing_information": missing_info,
        },
        "score_methodology": {
            "job_compatibility_formula": compat_formula,
            "resume_quality_formula": quality_formula,
            "missing_sections": parsed_resume.get("missing_sections") or [],
            "disclaimer": "Transparent automated heuristic evaluation — not an actual employer ATS outcome or guarantee of shortlisting.",
        },
        "skill_gap": {
            "acquired_core": acquired_core,
            "missing_core": missing_core,
            "acquired_optional": acquired_optional,
            "missing_optional": missing_optional,
        },
        "custom_jd_analysis": {
            "has_custom_jd": bool(custom_jd),
            "matched_skills": jd_matched,
            "missing_skills": jd_missing,
        },
        "enhancements": enhancements,
        "boost_keywords": boost_keywords[:10],
        "learning_roadmap": role_taxonomy.get("learning_roadmap", []),
        "recommended_projects": role_taxonomy.get("recommended_projects", []),
    }
