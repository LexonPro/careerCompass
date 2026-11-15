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
    except Exception as e:
        print(f"Notice: Could not load ML model artifacts: {e}")


def predict_role_ml(resume_text):
    """Predicts candidate job role probability distribution using trained ML model."""
    if not ML_CLASSIFIER or not ML_VECTORIZER or not resume_text.strip():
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
    except Exception as e:
        print(f"ML Role Prediction Exception: {e}")
        return {"predicted_role": "Unknown", "confidence": 0.0, "probabilities": {}}


def compute_tfidf_similarity(resume_text, target_text):
    """Computes Cosine Similarity between resume and target description combining domain and pairwise TF-IDF."""
    if not resume_text.strip() or not target_text.strip():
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
        return ml_sim
    if pair_sim is not None:
        return pair_sim

    # Fallback word-intersection similarity
    words_res = set(re.findall(r"\w+", cleaned_resume))
    words_tar = set(re.findall(r"\w+", cleaned_target))
    if not words_tar:
        return 0.0
    intersection = words_res.intersection(words_tar)
    return len(intersection) / float(len(words_tar))


def evaluate_resume_ats(parsed_resume, role_taxonomy, custom_jd=""):
    """
    Evaluates resume using trained ML models for ATS Match Score, ML Role Prediction,
    Skill Gap Analysis, Custom JD Alignment, and Readiness Scorecard.
    """
    resume_skills = set(parsed_resume["skills"])
    core_skills = set(role_taxonomy.get("core_skills", []))
    optional_skills = set(role_taxonomy.get("optional_skills", []))

    # 1. Run Machine Learning Role Classifier Prediction
    ml_prediction = predict_role_ml(parsed_resume["raw_text"])

    # 2. Skill Gap Analysis
    acquired_core = sorted(list(resume_skills.intersection(core_skills)))
    missing_core = sorted(list(core_skills.difference(resume_skills)))
    acquired_optional = sorted(list(resume_skills.intersection(optional_skills)))
    missing_optional = sorted(list(optional_skills.difference(resume_skills)))

    # 3. Optional Custom JD Skill Extraction
    custom_jd = (custom_jd or "").strip()
    jd_skills = set(parser_engine.extract_skills(custom_jd)) if custom_jd else set()
    jd_matched = sorted(list(resume_skills.intersection(jd_skills)))
    jd_missing = sorted(list(jd_skills.difference(resume_skills)))

    # 4. Compute Coverage Ratios & TF-IDF Similarity
    core_coverage = len(acquired_core) / max(len(core_skills), 1)
    optional_coverage = len(acquired_optional) / len(optional_skills) if optional_skills else 0.0

    target_corpus = (
        f"{role_taxonomy['role_name']} {role_taxonomy['description']} "
        f"{' '.join(role_taxonomy.get('core_skills', []))} "
        f"{' '.join(role_taxonomy.get('optional_skills', []))} {custom_jd}"
    )
    tfidf_sim = compute_tfidf_similarity(parsed_resume["raw_text"], target_corpus)

    if jd_skills:
        jd_coverage = len(jd_matched) / max(len(jd_skills), 1)
        ats_score_raw = (core_coverage * 0.42) + (jd_coverage * 0.23) + (optional_coverage * 0.05) + (tfidf_sim * 0.30)
    else:
        ats_score_raw = (core_coverage * 0.52) + (optional_coverage * 0.13) + (tfidf_sim * 0.35)

    ats_score = round(min(max(ats_score_raw * 100 * 1.25, 25.0), 98.0), 1)

    # 5. Readiness Scorecard Components
    if optional_skills:
        tech_score = round(min(((core_coverage * 0.85) + (optional_coverage * 0.15)) * 100, 100.0), 1)
    else:
        tech_score = round(core_coverage * 100, 1)

    word_count = parsed_resume["word_count"]
    if 350 <= word_count <= 750:
        structure_score = 95.0
    elif 200 <= word_count < 350:
        structure_score = 75.0
    elif 750 < word_count <= 1100:
        structure_score = 80.0
    else:
        structure_score = 55.0

    action_verb_count = len(parsed_resume["action_verbs"])
    metrics_count = parsed_resume["metrics_count"]
    impact_score = min(round((action_verb_count * 12) + (metrics_count * 15), 1), 100.0)
    impact_score = max(impact_score, 40.0)

    readability_score = ats_score

    readiness_score = round(
        (tech_score * 0.40) + (readability_score * 0.30) + (impact_score * 0.15) + (structure_score * 0.15),
        1,
    )

    # 6. Actionable Resume Enhancements
    enhancements = []
    if parsed_resume.get("email") == "Not found" or parsed_resume.get("phone") == "Not found":
        enhancements.append("Include a clearly formatted email address and phone number in the header so recruiters and ATS parsers can contact you.")
    if word_count < 200:
        enhancements.append(f"Expand your project and experience descriptions (currently {word_count} words; target 350-750 words for optimal ATS context).")
    elif word_count > 900:
        enhancements.append(f"Condense your resume to a focused 1-page layout (currently {word_count} words; ideal range is 350-750 words).")
    if action_verb_count < 3:
        enhancements.append("Start project bullet points with strong technical action verbs (e.g., Developed, Engineered, Optimized, Architected).")
    if metrics_count < 2:
        enhancements.append("Include quantifiable achievements and metrics (e.g., 'Improved query speed by 35%', 'Processed 10,000+ records').")
    if jd_missing:
        enhancements.append(f"Address missing keywords from the target Job Description: {', '.join(jd_missing[:5])}.")
    if missing_core:
        enhancements.append(f"Incorporate missing target core keywords into project details: {', '.join(missing_core[:4])}.")
    if parsed_resume["bullet_count"] < 4:
        enhancements.append("Structure work experiences and key projects using concise bullet points rather than dense paragraphs.")
    if not parsed_resume.get("github") or parsed_resume.get("github") == "Not found":
        enhancements.append("Add a direct link to your active GitHub profile in the header section.")

    # Ordered deduplicated keyword suggestions (JD missing first, then core, then optional)
    boost_keywords = list(dict.fromkeys(jd_missing + missing_core + missing_optional))

    return {
        "ats_score": ats_score,
        "readiness_score": readiness_score,
        "ml_prediction": ml_prediction,
        "scorecard": {
            "technical_alignment": tech_score,
            "ats_readability": readability_score,
            "impact_metrics": impact_score,
            "structure_formatting": structure_score,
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
