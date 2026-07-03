"""Training script for the sentiment classification model."""
import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.pipeline import Pipeline  # pylint: disable=import-error
from sklearn.feature_extraction.text import TfidfVectorizer  # pylint: disable=import-error
from sklearn.linear_model import LogisticRegression  # pylint: disable=import-error
from sklearn.model_selection import train_test_split  # pylint: disable=import-error
from sklearn.metrics import classification_report  # pylint: disable=import-error


def train(data_path: str, output_path: str):
    """Train a TF-IDF + LogisticRegression sentiment model and save it to *output_path*."""
    df = pd.read_csv(data_path)
    if not {'text', 'label'}.issubset(df.columns):
        raise ValueError('Training CSV must contain columns: text,label')
    x_train, x_test, y_train, y_test = train_test_split(
        df['text'], df['label'], test_size=0.2, random_state=42, stratify=df['label']
    )
    clf_pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=5000)),
        ('clf', LogisticRegression(max_iter=1000, class_weight='balanced'))
    ])
    clf_pipeline.fit(x_train, y_train)
    preds = clf_pipeline.predict(x_test)
    print(classification_report(y_test, preds))
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf_pipeline, output_path)
    print(f'Saved model to {output_path}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', default='data/sentiment_training_data.csv')
    parser.add_argument('--out', default='models/sentiment_model.joblib')
    args = parser.parse_args()
    train(args.data, args.out)
