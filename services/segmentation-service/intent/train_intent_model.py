import argparse
from pathlib import Path
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import joblib

def train(data_path: str, output_path: str):
    df = pd.read_csv(data_path)
    if not {'text', 'label'}.issubset(df.columns):
        raise ValueError('Training CSV must contain columns: text,label')
    X_train, X_test, y_train, y_test = train_test_split(df['text'], df['label'], test_size=0.2, random_state=42, stratify=df['label'])
    base_svm = LinearSVC(class_weight='balanced')
    calibrated = CalibratedClassifierCV(base_svm, method='sigmoid', cv=3)
    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(ngram_range=(1,2), min_df=1, max_features=5000)),
        ('clf', calibrated)
    ])
    pipeline.fit(X_train, y_train)
    preds = pipeline.predict(X_test)
    print(classification_report(y_test, preds))
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, output_path)
    print(f'Saved model to {output_path}')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', default='data/intent_training_data.csv')
    parser.add_argument('--out', default='models/intent_model.joblib')
    args = parser.parse_args()
    train(args.data, args.out)
