from pathlib import Path
import sys

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.data_validation import load_dataset


@pytest.fixture(scope="session")
def dataset_path() -> Path:
    path = BACKEND_DIR / "data" / "raw" / "ai4i2020.csv"
    if not path.is_file():
        pytest.skip("AI4I dataset not downloaded; run backend/scripts/download_ai4i2020.py")
    return path


@pytest.fixture(scope="session")
def dataset(dataset_path: Path):
    return load_dataset(dataset_path)


@pytest.fixture(scope="session")
def model_split(dataset):
    from app.ml.preprocessing import stratified_split

    return stratified_split(dataset)


@pytest.fixture(scope="session")
def small_random_forest(model_split):
    from app.ml.model_training import build_random_forest_pipeline

    pipeline = build_random_forest_pipeline(
        {
            "n_estimators": 10,
            "max_depth": 4,
            "min_samples_split": 2,
            "min_samples_leaf": 1,
            "class_weight": "balanced",
            "random_state": 42,
            "n_jobs": 1,
        }
    )
    pipeline.fit(model_split[0], model_split[2])
    return pipeline


@pytest.fixture(scope="session")
def small_xgboost(model_split):
    from app.ml.model_training import build_xgboost_pipeline, calculate_scale_pos_weight

    pipeline = build_xgboost_pipeline(
        calculate_scale_pos_weight(model_split[2]),
        {
            "n_estimators": 20,
            "max_depth": 3,
            "learning_rate": 0.1,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "random_state": 42,
            "n_jobs": 1,
        },
    )
    pipeline.fit(model_split[0], model_split[2])
    return pipeline