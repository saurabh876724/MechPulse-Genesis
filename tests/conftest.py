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