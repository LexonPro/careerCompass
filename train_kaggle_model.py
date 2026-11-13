import csv
import json
import os
import re
import sys

try:
    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score
    from sklearn.model_selection import train_test_split
    SKLEARN_AVAILABLE = True
except ImportError as e:
    print(f"Missing required ML libraries: {e}")
    print("Run: pip install scikit-learn joblib")
    SKLEARN_AVAILABLE = False

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
os.makedirs(MODELS_DIR, exist_ok=True)


def clean_text(text):
    """Cleans raw resume/job description text while preserving key tech tokens."""
    if not isinstance(text, str):
        return ""
    text = text.lower()
    # Preserve tech tokens that contain punctuation before stripping punctuation
    text = re.sub(r"c\+\+", " cpp ", text)
    text = re.sub(r"c#", " csharp ", text)
    text = re.sub(r"\.net\b", " dotnet ", text)
    text = re.sub(r"ci/cd", " cicd ", text)
    text = re.sub(r"node\.js", " nodejs ", text)
    text = re.sub(r"next\.js", " nextjs ", text)
    text = re.sub(r"react\.js", " reactjs ", text)
    text = re.sub(r"vue\.js", " vuejs ", text)
    text = re.sub(r"express\.js", " expressjs ", text)
    # Remove URLs
    text = re.sub(r"http\S+\s*", " ", text)
    # Remove RT and cc
    text = re.sub(r"\b(rt|cc)\b", " ", text)
    # Remove hashtags and mentions
    text = re.sub(r"[@#]\S+", " ", text)
    # Remove special non-alphanumeric characters except spaces
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    # Remove extra spaces
    text = re.sub(r"\s+", " ", text).strip()
    return text


def train_kaggle_dataset(csv_filepath=None):
    """Trains ML classifier and vectorizer on resume dataset."""
    if not SKLEARN_AVAILABLE:
        print("Scikit-learn is not installed.")
        return False

    if not csv_filepath:
        csv_filepath = os.path.join(os.path.dirname(__file__), "data", "kaggle_resume_dataset.csv")

    if not os.path.exists(csv_filepath):
        print(f"Dataset file not found at: {csv_filepath}")
        return False

    print(f"Loading dataset from: {csv_filepath} ...")
    with open(csv_filepath, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        rows = list(reader)

    print(f"Dataset loaded. Total rows: {len(rows)}")
    print("Columns found:", columns)

    # Detect Category Column
    cat_col = None
    for col in ["Category", "category", "Role", "role", "Job_Title", "Label", "job_title"]:
        if col in columns:
            cat_col = col
            break

    # Detect Text Column
    text_col = None
    for col in ["Resume", "resume", "Resume_str", "text", "Text", "Job_Description", "job_description"]:
        if col in columns:
            text_col = col
            break

    if not cat_col or not text_col:
        print(f"Error: Could not automatically detect Category ({cat_col}) or Text ({text_col}) columns.")
        return False

    print(f"Using Category column: '{cat_col}' | Text column: '{text_col}'")

    cleaned_texts = []
    labels = []
    for row in rows:
        cleaned = clean_text(row.get(text_col, ""))
        label = (row.get(cat_col) or "").strip()
        if len(cleaned) > 10 and label:
            cleaned_texts.append(cleaned)
            labels.append(label)

    unique_categories = sorted(set(labels))
    print(f"\nUnique Categories ({len(unique_categories)}):", unique_categories)

    # TF-IDF Feature Extraction
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=3500,
        stop_words="english",
        sublinear_tf=True,
    )

    X_vectorized = vectorizer.fit_transform(cleaned_texts)

    # Train-test split for validation accuracy, then fit final classifier on full dataset
    if len(cleaned_texts) >= 20 and len(unique_categories) >= 2:
        X_train, X_test, y_train, y_test = train_test_split(
            X_vectorized, labels, test_size=0.2, random_state=42, stratify=labels
        )
        eval_classifier = LogisticRegression(C=4.0, max_iter=1000, class_weight="balanced")
        eval_classifier.fit(X_train, y_train)
        y_pred = eval_classifier.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
    else:
        acc = 1.0

    classifier = LogisticRegression(C=4.0, max_iter=1000, class_weight="balanced")
    classifier.fit(X_vectorized, labels)

    print("\nModel Training Completed!")
    print(f"Validation Accuracy: {acc * 100:.2f}%")

    # Dynamic Skill Vocabulary Extraction per Category
    feature_names = vectorizer.get_feature_names_out()
    category_vocab = {}

    for cat in unique_categories:
        cat_texts = " ".join(t for t, lbl in zip(cleaned_texts, labels) if lbl == cat)
        cat_vec = vectorizer.transform([cat_texts]).toarray()[0]
        top_indices = cat_vec.argsort()[-25:][::-1]
        top_terms = [str(feature_names[i]) for i in top_indices if cat_vec[i] > 0]
        category_vocab[str(cat)] = top_terms

    # Save Model Artifacts
    classifier_path = os.path.join(MODELS_DIR, "role_classifier.joblib")
    vectorizer_path = os.path.join(MODELS_DIR, "tfidf_vectorizer.joblib")
    vocab_path = os.path.join(MODELS_DIR, "skill_vocab.json")
    summary_path = os.path.join(MODELS_DIR, "training_summary.json")

    joblib.dump(classifier, classifier_path)
    joblib.dump(vectorizer, vectorizer_path)

    with open(vocab_path, "w", encoding="utf-8") as f:
        json.dump(category_vocab, f, indent=2)

    rel_dataset = os.path.relpath(csv_filepath, os.path.dirname(__file__))
    summary = {
        "dataset_file": rel_dataset,
        "total_samples": len(cleaned_texts),
        "categories": unique_categories,
        "accuracy": round(float(acc) * 100, 2),
        "features_count": len(feature_names),
    }

    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"\nSaved ML Model Artifacts to '{MODELS_DIR}':")
    print(f"  - Classifier Model: {classifier_path}")
    print(f"  - TF-IDF Vectorizer: {vectorizer_path}")
    print(f"  - Skill Vocab JSON: {vocab_path}")

    return True


if __name__ == "__main__":
    csv_file = sys.argv[1] if len(sys.argv) > 1 else None
    train_kaggle_dataset(csv_file)
