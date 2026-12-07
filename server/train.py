import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

import joblib
import mlflow
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline

from server.routing import CATEGORIES, THRESHOLD

RULES = {
    "roads": r"ям|выбоин|асфальт|дорог|разметк",
    "lighting": r"фонар|ламп|освещен|светильник|плафон",
    "waste": r"мусор|контейнер|свалк|отход|урн",
}
SEED = 42


def load_data(name):
    path = Path(__file__).with_name(name)
    return path, [line.split("\t", 1) for line in path.read_text(encoding="utf-8").splitlines()]


def baseline(text):
    hits = {label: len(re.findall(pattern, text.lower())) for label, pattern in RULES.items()}
    ranked = sorted(hits, key=hits.get, reverse=True)
    return ranked[0] if hits[ranked[0]] > hits[ranked[1]] else "manual"


def evaluate(labels, texts, raw, decisions):
    return {
        "macro_f1": f1_score(labels, raw, labels=list(CATEGORIES), average="macro", zero_division=0),
        "policy_macro_f1": f1_score(labels, decisions, labels=list(CATEGORIES), average="macro", zero_division=0),
        "manual_share": sum(label == "manual" for label in decisions) / len(labels),
        "errors": [
            {"text": text, "actual": actual, "prediction": prediction, "decision": decision}
            for text, actual, prediction, decision in zip(texts, labels, raw, decisions)
            if actual != prediction or decision == "manual"
        ],
    }


def train():
    fit_path, fit = load_data("train.tsv")
    holdout_path, holdout = load_data("holdout.tsv")
    normal = lambda text: " ".join(re.findall(r"\w+", text.lower()))
    for _, first in fit:
        first_tokens = set(normal(first).split())
        for _, second in holdout:
            second_tokens = set(normal(second).split())
            similarity = len(first_tokens & second_tokens) / len(first_tokens | second_tokens)
            if similarity >= 0.65:
                raise ValueError(f"Возможное пересечение обучения и теста: {first!r} / {second!r}")

    y_fit, x_fit = zip(*fit)
    labels, texts = zip(*holdout)
    model = make_pipeline(
        TfidfVectorizer(analyzer="char", ngram_range=(3, 5), sublinear_tf=True),
        LogisticRegression(C=12, random_state=SEED, max_iter=500),
    )
    model.fit(x_fit, y_fit)
    raw = model.predict(texts)
    scores = model.predict_proba(texts).max(axis=1)
    decisions = [label if score >= THRESHOLD else "manual" for label, score in zip(raw, scores)]
    rules = [baseline(text) for text in texts]
    results = {
        "rules": evaluate(labels, texts, rules, rules),
        "tfidf_logreg": evaluate(labels, texts, raw, decisions),
    }

    model_path = Path(os.environ.get("MODEL_FILE", "model.joblib")).resolve()
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    experiment_name = "kaliningrad-routing"
    artifact_root = Path(os.environ.get("ARTIFACT_ROOT", "mlartifacts")).resolve()
    if mlflow.get_experiment_by_name(experiment_name) is None:
        mlflow.create_experiment(experiment_name, artifact_location=artifact_root.as_uri())
    experiment = mlflow.set_experiment(experiment_name)
    with tempfile.TemporaryDirectory(dir=model_path.parent) as temp:
        candidate = Path(temp) / "model.joblib"
        joblib.dump(model, candidate)
        with mlflow.start_run(run_name="synthetic-holdout-v1") as run:
            mlflow.log_params({
                "dataset": "synthetic-v1",
                "train_sha256": hashlib.sha256(fit_path.read_bytes()).hexdigest(),
                "holdout_sha256": hashlib.sha256(holdout_path.read_bytes()).hexdigest(),
                "split": "independently authored holdout; no shared generation templates",
                "train_count": len(fit), "holdout_count": len(holdout),
                "seed": SEED, "threshold": THRESHOLD, "analyzer": "char",
                "ngram_range": "3,5", "sublinear_tf": True, "C": 12,
                "max_iter": 500, "sklearn": sklearn.__version__, "mlflow": mlflow.__version__,
                "keyword_rules": json.dumps(RULES),
            })
            for name, result in results.items():
                mlflow.log_metrics({f"{name}_{key}": result[key] for key in ("macro_f1", "policy_macro_f1", "manual_share")})
            mlflow.log_dict(results, "evaluation.json")
            for artifact in (fit_path, holdout_path, candidate):
                mlflow.log_artifact(str(artifact))
            url = f"http://127.0.0.1:5000/#/experiments/{experiment.experiment_id}/runs/{run.info.run_id}"
        candidate.replace(model_path)
    print(json.dumps({"run": url, **results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    train()
