import logging
import os
from functools import lru_cache
from pathlib import Path

import joblib

CATEGORIES = {
    "roads": {"label": "Дороги", "department": "Служба дорожного хозяйства"},
    "lighting": {"label": "Освещение", "department": "Служба наружного освещения"},
    "waste": {"label": "Отходы", "department": "Служба санитарного содержания"},
}

THRESHOLD = 0.48


@lru_cache(maxsize=1)
def load_model(path, modified_ns):
    return joblib.load(path)


def suggest(description):
    path = Path(os.environ.get("MODEL_FILE", "model.joblib"))
    try:
        model = load_model(path, path.stat().st_mtime_ns)
        scores = model.predict_proba([description])[0]
        index = scores.argmax()
        confidence = float(scores[index])
        category = str(model.classes_[index])
        if category not in CATEGORIES or confidence < THRESHOLD:
            return {"state": "uncertain"}
        return {"state": "suggested", "category": category, "confidence": confidence}
    except FileNotFoundError:
        return {"state": "unavailable"}
    except Exception:
        logging.getLogger(__name__).exception("Inference failed")
        return {"state": "unavailable"}
