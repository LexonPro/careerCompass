import os
import re
import json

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
        text_vector = ML_VECTORIZER.transform([resume_text.lower()])
        probs = ML_CLASSIFIER.predict_proba(text_vector)[0]
        classes = ML_CLASSIFIER.classes_

        prob_dict = {str(classes[i]): round(float(probs[i]) * 100, 1) for i in range(len(classes))}
        best_idx = probs.argmax()
        predicted_role = str(classes[best_idx])
        confidence = round(float(probs[best_idx]) * 100, 1)

        return {
            "predicted_role": predicted_role,
            "confidence": confidence,
            "probabilities": prob_dict
        }
    except Exception as e:
        print(f"ML Role Prediction Exception: {e}")
        return {"predicted_role": "Unknown", "confidence": 0.0, "probabilities": {}}

def compute_tfidf_similarity(resume_text, target_text):
    """Computes Cosine Similarity score between resume and target description using ML Vectorizer."""
    if not resume_text.strip() or not target_text.strip():
        return 0.0
    
    if ML_VECTORIZER:
        try:
            vecs = ML_VECTORIZER.transform([resume_text.lower(), target_text.lower()])
            sim = cosine_similarity(vecs[0:1], vecs[1:2])[0][0]
            return float(sim)
        except Exception:
            pass

    if SKLEARN_AVAILABLE:
        try:
            vectorizer = TfidfVectorizer(stop_words='english')
            matrix = vectorizer.fit_transform([resume_text, target_text])
            sim = cosine_similarity(matrix[0:1], matrix[1:2])[0][0]
            return float(sim)
        except Exception:
            pass

    # Fallback word-intersection Jaccard similarity
    words_res = set(re.findall(r'\w+', resume_text.lower()))
    words_tar = set(re.findall(r'\w+', target_text.lower()))
    if not words_tar:
        return 0.0
    intersection = words_res.intersection(words_tar)
    return len(intersection) / float(len(words_tar))

def evaluate_resume_ats(parsed_resume, role_taxonomy, custom_jd=""):
    """
    Evaluates resume using trained ML models for ATS Match Score, ML Role Prediction,
    Skill Gap Analysis, and Readiness Scorecard.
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

    # 3. Compute Core Skill Coverage Ratio (40% weight)
    core_coverage = len(acquired_core) / max(len(core_skills), 1)
    
    # 4. TF-IDF Similarity (30% weight)
    target_corpus = f"{role_taxonomy['role_name']} {role_taxonomy['description']} {' '.join(role_taxonomy['core_skills'])} {custom_jd}"
    tfidf_sim = compute_tfidf_similarity(parsed_resume["raw_text"], target_corpus)
    
    # Normalize similarity score to percentage scale
    ats_score_raw = (core_coverage * 0.55) + (tfidf_sim * 0.45)
    ats_score = round(min(max(ats_score_raw * 100 * 1.25, 25.0), 98.0), 1)

    # 5. Readiness Scorecard Components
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

    readiness_score = round((tech_score * 0.40) + (readability_score * 0.30) + (impact_score * 0.15) + (structure_score * 0.15), 1)

    # 6. Bullet Enhancements
    enhancements = []
    if len(parsed_resume["action_verbs"]) < 3:
        enhancements.append("Start project bullet points with strong technical action verbs (e.g., Developed, Engineered, Optimized, Architected).")
    if parsed_resume["metrics_count"] < 2:
        enhancements.append("Include quantifiable achievements and metrics (e.g., 'Improved query speed by 35%', 'Processed 10,000+ records').")
    if missing_core:
        enhancements.append(f"Incorporate missing target core keywords into project details: {', '.join(missing_core[:4]).title()}.")
    if parsed_resume["bullet_count"] < 4:
        enhancements.append("Structure work experiences and key projects using concise bullet points rather than dense paragraphs.")
    if not parsed_resume.get("github") or parsed_resume.get("github") == "Not found":
        enhancements.append("Add a direct link to your active GitHub profile in the header section.")

    boost_keywords = missing_core + missing_optional

    return {
        "ats_score": ats_score,
        "readiness_score": readiness_score,
        "ml_prediction": ml_prediction,
        "scorecard": {
            "technical_alignment": tech_score,
            "ats_readability": readability_score,
            "impact_metrics": impact_score,
            "structure_formatting": structure_score
        },
        "skill_gap": {
            "acquired_core": acquired_core,
            "missing_core": missing_core,
            "acquired_optional": acquired_optional,
            "missing_optional": missing_optional
        },
        "enhancements": enhancements,
        "boost_keywords": boost_keywords[:8],
        "learning_roadmap": role_taxonomy.get("learning_roadmap", []),
        "recommended_projects": role_taxonomy.get("recommended_projects", [])
    }
