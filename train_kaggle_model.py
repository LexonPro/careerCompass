import os
import sys
import re
import json
import csv
import pandas as pd
import numpy as np

try:
    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import classification_report, accuracy_score
    SKLEARN_AVAILABLE = True
except ImportError as e:
    print(f"Missing required ML libraries: {e}")
    print("Run: pip install scikit-learn pandas joblib")
    SKLEARN_AVAILABLE = False

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
os.makedirs(MODELS_DIR, exist_ok=True)

def clean_text(text):
    """Cleans raw resume/job description text."""
    if not isinstance(text, str):
        return ""
    # Remove URLs
    text = re.sub(r'http\S+\s*', ' ', text)
    # Remove RT and cc
    text = re.sub(r'\b(RT|cc)\b', ' ', text)
    # Remove hashtags and mentions
    text = re.sub(r'[@#]\S+', ' ', text)
    # Remove special non-alphanumeric characters except spaces
    text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
    # Remove extra spaces
    text = re.sub(r'\s+', ' ', text).strip().lower()
    return text

def train_kaggle_dataset(csv_filepath=None):
    """Trains ML classifier and vectorizer on Kaggle resume dataset."""
    if not SKLEARN_AVAILABLE:
        print("Scikit-learn is not installed.")
        return False

    if not csv_filepath:
        csv_filepath = os.path.join(os.path.dirname(__file__), "data", "kaggle_resume_dataset.csv")

    if not os.path.exists(csv_filepath):
        print(f"Dataset file not found at: {csv_filepath}")
        return False

    print(f"Loading Kaggle dataset from: {csv_filepath} ...")
    df = pd.read_csv(csv_filepath)
    print(f"Dataset loaded. Total rows: {len(df)}")
    print("Columns found:", df.columns.tolist())

    # Detect Category Column
    cat_col = None
    for col in ['Category', 'category', 'Role', 'role', 'Job_Title', 'Label', 'job_title']:
        if col in df.columns:
            cat_col = col
            break

    # Detect Text Column
    text_col = None
    for col in ['Resume', 'resume', 'Resume_str', 'text', 'Text', 'Job_Description', 'job_description']:
        if col in df.columns:
            text_col = col
            break

    if not cat_col or not text_col:
        print(f"Error: Could not automatically detect Category ({cat_col}) or Text ({text_col}) columns.")
        return False

    print(f"Using Category column: '{cat_col}' | Text column: '{text_col}'")

    # Clean text data
    df['cleaned_text'] = df[text_col].apply(clean_text)
    df = df[df['cleaned_text'].str.len() > 10]

    X = df['cleaned_text']
    y = df[cat_col]

    print(f"\nUnique Categories ({len(y.unique())}):", y.unique().tolist())

    # TF-IDF Feature Extraction
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=3500,
        stop_words='english',
        sublinear_tf=True
    )

    X_vectorized = vectorizer.fit_transform(X)

    # Train-test split (or train on full dataset if dataset size is small)
    if len(df) >= 20:
        X_train, X_test, y_train, y_test = train_test_split(X_vectorized, y, test_size=0.2, random_state=42, stratify=y)
    else:
        X_train, X_test, y_train, y_test = X_vectorized, X_vectorized, y, y

    # Train Classifier Model
    classifier = LogisticRegression(C=1.0, max_iter=1000)
    classifier.fit(X_train, y_train)

    y_pred = classifier.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    print(f"\nModel Training Completed!")
    print(f"Validation Accuracy: {acc * 100:.2f}%")

    # Dynamic Skill Vocabulary Extraction per Category
    feature_names = vectorizer.get_feature_names_out()
    category_vocab = {}

    for cat in y.unique():
        cat_texts = " ".join(df[df[cat_col] == cat]['cleaned_text'])
        cat_vec = vectorizer.transform([cat_texts]).toarray()[0]
        top_indices = cat_vec.argsort()[-25:][::-1]
        top_terms = [feature_names[i] for i in top_indices if cat_vec[i] > 0]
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

    summary = {
        "dataset_file": csv_filepath,
        "total_samples": len(df),
        "categories": y.unique().tolist(),
        "accuracy": round(float(acc) * 100, 2),
        "features_count": len(feature_names)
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
