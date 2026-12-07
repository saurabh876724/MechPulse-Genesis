from pathlib import Path
import sys

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.data_validation import load_dataset


def _test_database_url() -> str:
    """Resolve DATABASE_URL_TEST, refusing to ever point at the dev database."""
    from app.core.config import get_settings

    settings = get_settings()
    url = settings.database_url_test
    if not url:
        pytest.skip("DATABASE_URL_TEST is not configured; database tests skipped.")
    if url == settings.database_url:
        pytest.fail("DATABASE_URL_TEST must differ from DATABASE_URL (dev database).")
    return url


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return _test_database_url()


@pytest.fixture(scope="session")
def database_manager(tmp_path_factory, test_database_url):
    """One migrated database per session, built from the reviewed migrations."""
    from alembic import command
    from alembic.config import Config

    from app.database.session import DatabaseManager

    manager = DatabaseManager(test_database_url)
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.cmd_opts = type("Opts", (), {"x": [f"dburl={test_database_url}"]})()
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
    yield manager
    manager.dispose()


@pytest.fixture()
def db_session(database_manager):
    """Per-test session wrapped in an outer transaction + SAVEPOINT.

    Everything the test writes is rolled back afterwards, so tests share one
    migrated database without leaking state.
    """
    from sqlalchemy.orm import Session

    connection = database_manager.engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


@pytest.fixture()
def db_repository(db_session):
    """Repository whose sessions join the test transaction via SAVEPOINTs."""
    from sqlalchemy.orm import sessionmaker

    from app.database.repository import DatabaseTelemetryRepository

    factory = sessionmaker(
        bind=db_session.connection(),
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    return DatabaseTelemetryRepository(factory)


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