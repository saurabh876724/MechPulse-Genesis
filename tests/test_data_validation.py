import pandas as pd
import pytest

from app.ml.data_validation import EXPECTED_COLUMNS, TARGET_COLUMN, load_dataset, validate_schema


def test_dataset_loads_successfully(dataset):
    assert isinstance(dataset, pd.DataFrame)
    assert dataset.shape == (10000, 14)


def test_expected_columns_exist(dataset):
    assert list(dataset.columns) == list(EXPECTED_COLUMNS)


def test_target_column_exists(dataset):
    assert TARGET_COLUMN in dataset.columns
    assert set(dataset[TARGET_COLUMN].unique()) == {0, 1}


def test_no_missing_values(dataset):
    assert int(dataset.isna().sum().sum()) == 0


def test_validate_schema_rejects_missing_column(dataset):
    broken = dataset.drop(columns=["Torque [Nm]"])
    with pytest.raises(ValueError, match="Missing required columns"):
        validate_schema(broken)


def test_validate_schema_rejects_invalid_target(dataset):
    broken = dataset.head(20).copy()
    broken.loc[broken.index[0], TARGET_COLUMN] = 2
    with pytest.raises(ValueError, match="binary 0/1"):
        validate_schema(broken)


def test_validate_schema_rejects_missing_value(dataset):
    broken = dataset.head(20).copy()
    broken.loc[broken.index[0], "Type"] = None
    with pytest.raises(ValueError, match="missing values"):
        validate_schema(broken)


def test_load_dataset_rejects_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_dataset(tmp_path / "missing.csv")