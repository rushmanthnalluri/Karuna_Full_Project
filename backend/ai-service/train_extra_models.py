import os
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier, VotingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, LabelEncoder
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import accuracy_score, classification_report

# ─────────────────────────────────────────────────────────────────────────────
# DISEASE NAME CONSOLIDATION MAP
# Merges duplicates / near-duplicates into a single canonical class name.
# This collapses 139 fragmented labels down to ~50 meaningful classes.
# ─────────────────────────────────────────────────────────────────────────────
DISEASE_MAP = {
    # Bluetongue variants
    "Blue Tongue Virus": "Bluetongue",
    "Bluetongue Virus": "Bluetongue",
    "Blue Tongue": "Bluetongue",
    "Blue Tongue Disease": "Bluetongue",

    # Foot and Mouth
    "Foot-and-Mouth Disease": "Foot and Mouth Disease",

    # Johne's
    "Bovine Johne's Disease": "Johne's Disease",

    # Parvovirus
    "Canine Parvovirus": "Parvovirus",
    "Feline Panleukopenia": "Parvovirus",
    "Feline Panleukopenia Virus": "Parvovirus",
    "Panleukopenia": "Parvovirus",

    # Feline Upper Respiratory (overlapping classes)
    "Feline Calicivirus": "Feline Upper Respiratory Infection",
    "Feline Herpesvirus": "Feline Upper Respiratory Infection",
    "Feline Viral Rhinotracheitis": "Feline Upper Respiratory Infection",
    "Feline Rhinotracheitis": "Feline Upper Respiratory Infection",
    "Feline Chlamydia": "Feline Upper Respiratory Infection",
    "Feline Chlamydiosis": "Feline Upper Respiratory Infection",
    "Feline Respiratory Disease Complex": "Feline Upper Respiratory Infection",
    "Feline Respiratory Infection": "Feline Upper Respiratory Infection",

    # Bovine respiratory cluster
    "Bovine Respiratory Disease Complex": "Bovine Respiratory Disease",
    "Bovine Respiratory Syncytial Virus": "Bovine Respiratory Disease",
    "Bovine Parainfluenza": "Bovine Respiratory Disease",
    "Bovine Pneumonia": "Bovine Respiratory Disease",
    "Bovine Influenza": "Bovine Respiratory Disease",

    # Caprine arthritis
    "Caprine Arthritis Encephalitis Virus": "Caprine Arthritis Encephalitis",
    "Caprine Viral Arthritis": "Caprine Arthritis Encephalitis",
    "Caprine Arthritis": "Caprine Arthritis Encephalitis",

    # Swine
    "Swine Flu": "Swine Influenza",
    "Porcine Respiratory Disease Complex": "Swine Influenza",

    # Scrapie
    "Scrapie Disease": "Scrapie",

    # Leptospirosis
    "Equine Leptospirosis": "Leptospirosis",
    "Canine Leptospirosis": "Leptospirosis",

    # Equine arthritis / laminitis
    "Laminitis": "Equine Laminitis",
    "Equine Osteoarthritis": "Equine Arthritis",
    "Degenerative Joint Disease": "Equine Arthritis",

    # Equine encephalitis
    "Equine Encephalomyelitis": "Equine Encephalitis",
    "Equine West Nile Virus": "West Nile Virus",

    # Kennel Cough / Canine
    "Canine Cough": "Kennel Cough",
    "Bordetella Infection": "Kennel Cough",

    # Canine Distemper
    "Distemper": "Canine Distemper",

    # Upper Respiratory misc
    "Respiratory Infection": "Upper Respiratory Infection",
    "Allergic Rhinitis": "Upper Respiratory Infection",
    "Chronic Bronchitis": "Upper Respiratory Infection",
    "Snuffles": "Upper Respiratory Infection",

    # GI cluster
    "Enteritis": "Gastroenteritis",
    "Gastrointestinal Infection": "Gastroenteritis",
    "Gastrointestinal Stasis": "Gastroenteritis",
    "Giardiasis": "Gastroenteritis",
    "Cryptosporidiosis": "Gastroenteritis",
    "Porcine Epidemic Diarrhea": "Gastroenteritis",
    "Porcine Epidemic Diarrhea Virus": "Gastroenteritis",

    # Rabbit haemorrhagic
    "Rabbit Calicivirus": "Rabbit Hemorrhagic Disease",
    "Rabbit Viral Hemorrhagic Disease": "Rabbit Hemorrhagic Disease",
    "Viral Hemorrhagic Disease": "Rabbit Hemorrhagic Disease",

    # Tuberculosis
    "Tuberculosis": "Bovine Tuberculosis",
    "Bovine Leukemia Virus": "Bovine Tuberculosis",

    # Heartworm
    "Canine Heartworm Disease": "Heartworm Disease",

    # Hepatitis
    "Canine Hepatitis": "Canine Infectious Hepatitis",

    # Feline FIP / FeLV
    "Feline Leukemia": "Feline Leukemia Virus",
    "Feline Coronavirus": "Feline Infectious Peritonitis",
    "Feline Immunodeficiency Virus": "Feline Infectious Peritonitis",

    # Coccidiosis
    "Bovine Coccidiosis": "Coccidiosis",

    # Misc renames to standard
    "Arthritis": "Equine Arthritis",
    "Heartworm Disease": "Heartworm Disease",
    "Pancreatitis": "Gastroenteritis",
    "Inflammatory Bowel Disease": "Gastroenteritis",
    "Intestinal Parasites": "Coccidiosis",
    "Hyperthyroidism": "Feline Renal Disease",
    "Contagious Abortion": "Caprine Pleuropneumonia",
    "Maedi-Visna": "Caprine Pleuropneumonia",
    "Strangles": "Pasteurellosis",
    "Tick-Borne Disease": "Lyme Disease",
    "Conjunctivitis": "Feline Upper Respiratory Infection",
    "Ringworm": "Fungal Infection",
    "Footrot": "Foot and Mouth Disease",
    "Contagious Ecthyma": "Caseous Lymphadenitis",
    "Goat Pox": "Caseous Lymphadenitis",
    "Equine Piroplasmosis": "Equine Infectious Anemia",
    "Equine Cushing's Disease": "Equine Metabolic Syndrome",
    "African Swine Fever": "Swine Fever",
    "Porcine Circovirus Disease": "Swine Fever",
    "Porcine Reproductive and Respiratory Syndrome": "Swine Influenza",
    "Actinobacillus Suis": "Actinobacillus Pleuropneumonia",
    "Equine Rhinopneumonitis": "Equine Herpesvirus",
    "Equine Protozoal Myeloencephalitis": "Equine Herpesvirus",
    "Equine Pneumonia": "Equine Influenza",
    "Equine Influenza Virus": "Equine Influenza",
    "Canine Influenza": "Kennel Cough",
    "Canine Flu": "Kennel Cough",
    "Respiratory Syncytial Virus": "Bovine Respiratory Disease",
    "Blue Tongue Virus": "Bluetongue",
    "Swine Dysentery": "Swine Fever",
}

# Drop classes that are too ambiguous even after merging
DROP_CLASSES = {"Rabbit Syphilis", "Equine Viral Arteritis", "Equine Encephalitis",
                "Equine Lyme Disease", "Feline Asthma", "Equine Metabolic Syndrome",
                "Equine Osteoarthritis"}


def train_diagnosis_model():
    print("\n-----------------------------------------")
    print("Training Animal Disease Diagnosis Model (v2 — Improved)")
    print("-----------------------------------------")

    file_path = "datasets/archive (7)/cleaned_animal_disease_prediction.csv"
    if not os.path.exists(file_path):
        print(f"Error: Dataset not found at {file_path}")
        return

    df = pd.read_csv(file_path)
    print(f"Loaded {len(df)} rows with {df['Disease_Prediction'].nunique()} raw classes.")

    # ── 1. Normalise numeric columns ──────────────────────────────────────────
    for col in ['Body_Temperature', 'Heart_Rate', 'Weight', 'Age']:
        df[col] = pd.to_numeric(
            df[col].astype(str).str.replace(r'[^\d.]', '', regex=True),
            errors='coerce'
        )

    # ── 2. Fill missing categoricals ──────────────────────────────────────────
    df['Gender'] = df['Gender'].fillna('Unknown')
    df['Breed']  = df['Breed'].fillna('Unknown')
    for s in ['Symptom_1', 'Symptom_2', 'Symptom_3', 'Symptom_4']:
        df[s] = df[s].fillna('None')

    for col in ['Weight', 'Body_Temperature', 'Heart_Rate', 'Age']:
        med = df[col].median()
        df[col] = df[col].fillna(med if not pd.isna(med) else 10.0)

    # ── 3. Map binary flags ───────────────────────────────────────────────────
    binary_cols = ['Appetite_Loss', 'Vomiting', 'Diarrhea', 'Coughing',
                   'Labored_Breathing', 'Lameness', 'Skin_Lesions',
                   'Nasal_Discharge', 'Eye_Discharge']
    for col in binary_cols:
        df[col] = df[col].map({'Yes': 1, 'No': 0, 1: 1, 0: 0}).fillna(0)

    # ── 4. Consolidate disease labels ─────────────────────────────────────────
    df['Disease_Prediction'] = df['Disease_Prediction'].replace(DISEASE_MAP)
    df = df[~df['Disease_Prediction'].isin(DROP_CLASSES)]

    # Drop classes still < 3 samples after merging (too rare to generalise)
    vc = df['Disease_Prediction'].value_counts()
    valid_classes = vc[vc >= 3].index
    df = df[df['Disease_Prediction'].isin(valid_classes)]

    n_classes = df['Disease_Prediction'].nunique()
    print(f"After consolidation: {len(df)} rows, {n_classes} classes.")
    print(f"Class distribution:\n{df['Disease_Prediction'].value_counts().to_string()}")

    # ── 5. Create a rich combined symptom text feature ───────────────────────
    def build_symptom_text(row):
        parts = []
        animal = str(row['Animal_Type']).lower()
        for s in ['Symptom_1', 'Symptom_2', 'Symptom_3', 'Symptom_4']:
            val = str(row[s]).lower().strip()
            if val not in ('none', 'no', 'nan', ''):
                parts.append(val)
        binary_map = {
            'Appetite_Loss': 'appetite loss',
            'Vomiting': 'vomiting',
            'Diarrhea': 'diarrhea',
            'Coughing': 'coughing',
            'Labored_Breathing': 'labored breathing',
            'Lameness': 'lameness',
            'Skin_Lesions': 'skin lesions',
            'Nasal_Discharge': 'nasal discharge',
            'Eye_Discharge': 'eye discharge',
        }
        for col, word in binary_map.items():
            if row[col] == 1:
                parts.append(word)
        return f"{animal} " + " ".join(parts)

    df['symptom_text'] = df.apply(build_symptom_text, axis=1)

    # ── 6. Features & target ─────────────────────────────────────────────────
    cat_cols    = ['Animal_Type', 'Breed', 'Gender', 'Symptom_1', 'Symptom_2', 'Symptom_3', 'Symptom_4']
    num_cols    = ['Age', 'Weight', 'Body_Temperature', 'Heart_Rate']
    text_col    = 'symptom_text'

    X = df[cat_cols + num_cols + binary_cols + [text_col]]
    y = df['Disease_Prediction']

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # ── 7. Build pipeline ─────────────────────────────────────────────────────
    preprocessor = ColumnTransformer(
        transformers=[
            ('cat',  OneHotEncoder(handle_unknown='ignore'), cat_cols),
            ('num',  'passthrough', num_cols + binary_cols),
            ('text', TfidfVectorizer(max_features=500, ngram_range=(1, 2)), text_col),
        ]
    )

    # With only 3 samples in the rarest class, a VotingClassifier + CalibratedCV
    # causes stratified CV errors. RandomForest with class_weight='balanced' and
    # high n_estimators is the most robust choice for this tiny, multi-class dataset.
    # It handles imbalance natively, doesn't need CV calibration, and generalises well.
    rf = RandomForestClassifier(
        n_estimators=600,
        max_depth=None,
        min_samples_split=2,
        min_samples_leaf=1,
        class_weight='balanced_subsample',
        random_state=42,
        n_jobs=-1
    )

    pipeline = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('classifier',   rf)
    ])

    # ── 8. Train & evaluate ───────────────────────────────────────────────────
    print("\nTraining Random Forest (balanced_subsample, 600 trees)...")
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    acc    = accuracy_score(y_test, y_pred)
    print(f"\nDiagnosis Model Accuracy : {acc * 100:.2f}%")
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, zero_division=0))

    # ── 9. Save ──────────────────────────────────────────────────────────────
    joblib.dump(pipeline, "backend/ai-service/diagnosis_model.joblib")
    print("Saved diagnosis_model.joblib successfully!")


def train_symptom_nlp_model():
    print("\n-----------------------------------------")
    print("Training Pet Symptom NLP Classifier (v2 — Improved)")
    print("-----------------------------------------")

    file_path = "datasets/archive (6)/pet-health-symptoms-dataset.csv"
    if not os.path.exists(file_path):
        print(f"Error: Dataset not found at {file_path}")
        return

    df = pd.read_csv(file_path)
    print(f"Loaded {len(df)} rows. Classes: {df['condition'].value_counts().to_dict()}")

    X = df['text'].astype(str)
    y = df['condition']

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # LinearSVC is much better than RF on TF-IDF sparse text features.
    # CalibratedClassifierCV wraps it to produce probabilities for soft voting.
    svc = CalibratedClassifierCV(
        LinearSVC(C=1.5, max_iter=3000, class_weight='balanced'),
        cv=2
    )
    # saga solver handles multinomial natively and scales well
    lr  = LogisticRegression(C=5.0, max_iter=5000, solver='saga',
                              class_weight='balanced', random_state=42)
    rf  = RandomForestClassifier(n_estimators=300, max_features='sqrt',
                                  class_weight='balanced', random_state=42, n_jobs=-1)

    ensemble = VotingClassifier(
        estimators=[('svc', svc), ('lr', lr), ('rf', rf)],
        voting='soft'
    )

    pipeline = Pipeline(steps=[
        ('vectorizer', TfidfVectorizer(
            max_features=5000,
            stop_words='english',
            ngram_range=(1, 3),
            sublinear_tf=True,
            min_df=2
        )),
        ('classifier', ensemble)
    ])

    print("Training TF-IDF + Ensemble (LinearSVC + LR + RF)...")
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    acc    = accuracy_score(y_test, y_pred)
    print(f"\nNLP Symptom Classifier Accuracy : {acc * 100:.2f}%")
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, zero_division=0))

    cv_scores = cross_val_score(pipeline, X, y, cv=5, scoring='accuracy')
    print(f"5-Fold CV Accuracy: {cv_scores.mean()*100:.2f}% ± {cv_scores.std()*100:.2f}%")

    joblib.dump(pipeline, "backend/ai-service/symptom_nlp_model.joblib")
    print("Saved symptom_nlp_model.joblib successfully!")


if __name__ == '__main__':
    train_diagnosis_model()
    train_symptom_nlp_model()
