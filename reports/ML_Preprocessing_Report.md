# MechPulse Genesis — ML Preprocessing Report

**Project:** MechPulse Genesis

**Application:** MechPulse AI

**Tagline:** Predict Failures. Prevent Downtime. Improve Performance.

This report documents Task 3: reusable, leakage-safe preprocessing and feature engineering for the AI4I 2020 Predictive Maintenance Dataset. It prepares data for future Random Forest and XGBoost experiments. No model training, failure prediction, simulator, Isolation Forest, Gemini integration, RAG, or React frontend is implemented in this task.

## 1. Dataset overview

- **Dataset:** AI4I 2020 Predictive Maintenance Dataset
- **Official source:** [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
- **DOI:** [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C)
- **License:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Raw file:** `backend/data/raw/ai4i2020.csv`
- **SHA-256:** `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e`
- **Rows:** 10,000
- **Columns:** 14
- **Missing cells:** 0
- **Duplicate rows:** 0
- **Primary target:** `Machine failure`

The dataset is synthetic. Row order is not treated as verified machine chronology. The original CSV is preserved unchanged and is intentionally excluded from Git.

## 2. Selected features

The predictive feature set contains six columns:

| Feature | Role | Unit / type |
|---|---|---|
| Type | Categorical feature | L / M / H quality variant |
| Air temperature [K] | Numerical feature | Kelvin |
| Process temperature [K] | Numerical feature | Kelvin |
| Rotational speed [rpm] | Numerical feature | rpm |
| Torque [Nm] | Numerical feature | N·m |
| Tool wear [min] | Numerical feature | minutes |

After preprocessing, the model-ready matrix has eight columns:

1. Air temperature [K]
2. Process temperature [K]
3. Rotational speed [rpm]
4. Torque [Nm]
5. Tool wear [min]
6. Type_H
7. Type_L
8. Type_M

## 3. Excluded features and reasons

| Excluded column | Reason |
|---|---|
| UDI | Unit identifier; not a predictive measurement. The distributed CSV uses `UDI`; UCI metadata calls the same identifier `UID`. |
| UID | Identifier alias excluded defensively when present. |
| Product ID | Identifier containing quality variant and serial number; risks identifier leakage and duplicates Type information. |
| TWF | Failure-mode label directly associated with the failure-generation process; target leakage risk. |
| HDF | Failure-mode label directly associated with the failure-generation process; target leakage risk. |
| PWF | Failure-mode label directly associated with the failure-generation process; target leakage risk. |
| OSF | Failure-mode label directly associated with the failure-generation process; target leakage risk. |
| RNF | Failure-mode label directly associated with the failure-generation process; target leakage risk. |
| Machine failure | Primary target; separated from features. |

Failure-mode labels are not used as predictive features. They remain available through `get_failure_mode_frame()` for exploratory failure-mode analysis only.

## 4. Target distribution

| Partition | Total | Normal (0) | Failure (1) | Normal % | Failure % | Normal : failure |
|---|---:|---:|---:|---:|---:|---:|
| Full dataset | 10,000 | 9,661 | 339 | 96.61 | 3.39 | 28.50 : 1 |
| Training | 8,000 | 7,729 | 271 | 96.6125 | 3.3875 | 28.52 : 1 |
| Testing | 2,000 | 1,932 | 68 | 96.60 | 3.40 | 28.41 : 1 |

The failure class is rare. Future model evaluation should use failure-sensitive metrics such as precision, recall, F1, PR-AUC, confusion matrices, and cost-aware thresholds rather than accuracy alone.

## 5. Train/test split details

- **Split method:** `sklearn.model_selection.train_test_split`
- **Stratification:** `Machine failure`
- **Training fraction:** 80%
- **Testing fraction:** 20%
- **Random state:** 42
- **Training rows:** 8,000
- **Testing rows:** 2,000
- **Overlap:** none; train and test index sets are disjoint and cover all 10,000 records.
- **Reproducibility:** repeated splits with the same random state produce identical indices and processed matrices.

The split is performed before fitting preprocessing transformations.

## 6. Encoding strategy

`Type` is encoded with `OneHotEncoder(handle_unknown="ignore", sparse_output=False)`.

- Known categories in the training data become `Type_H`, `Type_L`, and `Type_M`.
- Unknown future categories are encoded as all-zero categorical columns instead of raising an error.
- One-hot encoding is appropriate for tree-based models because it avoids imposing an artificial ordinal relationship on L/M/H.
- No scaling is applied to numerical features. Random Forest and XGBoost are scale-insensitive, so unnecessary standardization is avoided.

The numerical pipeline uses `SimpleImputer(strategy="median")`. The categorical pipeline uses `SimpleImputer(strategy="most_frequent")` before one-hot encoding. These imputers are fitted only on the training partition.

## 7. Missing-value handling

The original dataset contains **0 missing cells**. The pipeline nevertheless includes training-fitted imputers so future unseen records with missing values can be transformed safely:

- Numerical missing values are replaced with training medians.
- Categorical missing values are replaced with the training mode.
- Imputation statistics are never learned from the test partition or the full dataset before splitting.

Tests verify that transformed training and testing matrices contain only finite values and that unseen records with an unknown category or a missing numerical value can be processed.

## 8. Class imbalance strategies

No resampling is applied by default. The following strategies are documented for future experiments:

### 8.1 Class weighting

Balanced class weights computed from the training target are:

| Class | Weight |
|---|---:|
| Normal (0) | 0.51753137533963 |
| Failure (1) | 14.760147601476016 |

Class weighting can be passed to future Random Forest or XGBoost estimators. It preserves the original training distribution while increasing the cost of minority-class errors. It does not create synthetic records, but it may require threshold calibration and careful validation.

### 8.2 Random oversampling

An optional helper, `oversample_training_data()`, randomly resamples the minority class with replacement inside the training partition only. It is not applied by default.

Trade-offs:

- Can balance class counts without changing the test distribution.
- Simple and reproducible with a fixed random state.
- Duplicates minority records, which may increase overfitting risk.
- Must be applied only after splitting and ideally inside cross-validation folds.

### 8.3 SMOTE as an optional future experiment

SMOTE is not implemented or applied in Task 3. It would require an additional optional dependency such as `imbalanced-learn`. If evaluated later, it must be applied only to training data or inside training folds, never to the full dataset or test partition.

Trade-offs:

- Generates synthetic minority examples rather than exact duplicates.
- May help some linear or distance-sensitive decision boundaries.
- Can create unrealistic sensor combinations in a synthetic industrial dataset.
- Requires careful leakage control and experimental comparison.

No strategy is claimed to be superior without experimental evidence. Future model selection must compare strategies using leakage-safe validation and failure-sensitive metrics.

## 9. Leakage prevention

The pipeline implements the following safeguards:

1. Identifiers (`UDI`, `UID` alias, `Product ID`) are excluded from predictive features.
2. Failure-mode labels (`TWF`, `HDF`, `PWF`, `OSF`, `RNF`) are excluded from predictive features.
3. The primary target is separated before preprocessing.
4. Stratified train/test splitting occurs before fitting transformations.
5. Imputers and encoders are fitted only on training features.
6. Test data is transformed with the already fitted preprocessor and does not alter fitted state.
7. Optional oversampling helpers operate only on training data.
8. Serialized artifacts are fitted on the training partition and can be loaded for reproducible transformation.
9. Tests assert disjoint train/test indices, training-only fitted statistics, reproducibility, and safe unseen-record transformation.

## 10. Testing results

Pytest was executed in the existing project `.venv`.

- **Pytest version:** 8.3.4
- **Tests collected:** 26
- **Passed:** 26
- **Failed:** 0
- **Errors:** 0
- **Skipped:** 0
- **Result:** `26 passed in 1.10s`

Test coverage includes:

- Dataset loading and expected columns.
- Target presence and binary domain.
- Missing-value checks.
- Schema rejection of missing columns, invalid targets, and missing values.
- Identifier exclusion, including the `UID` alias.
- Failure-mode exclusion from predictive features.
- Failure-mode availability for exploratory analysis.
- Train/test dimensions and stratified class distribution.
- Disjoint train/test indices.
- Training-only imputer statistics.
- Finite processed matrices.
- Unseen records with unknown categories and missing numerical values.
- Test transformation does not change fitted state.
- Repeated execution reproducibility.
- Serialized preprocessor loading and transformation.
- Training-only class weights.
- Optional training-only oversampling.
- Unfitted preprocessor cannot transform.

Additional verification:

- `pip check`: no broken requirements.
- FastAPI import: `MechPulse AI 0.1.0`.
- Serialized `preprocessor.joblib` and `split_indices.npz` load successfully and match the reproducible split.

## 11. Generated artifacts

Generated artifacts are stored under `backend/data/processed/` and are intentionally excluded from Git:

| Artifact | Purpose |
|---|---|
| `preprocessor.joblib` | Fitted ColumnTransformer for reuse by future models |
| `split_indices.npz` | Reproducible train/test row indices |
| `preprocessing_metadata.json` | Execution statistics, feature names, class distributions, versions, and checksum |

The processed directory already exists and is protected by `.gitignore` except for `.gitkeep`.

## 12. Reproduction

Use the existing project virtual environment:

```powershell
.\.venv\Scripts\python.exe backend\scripts\download_ai4i2020.py
.\.venv\Scripts\python.exe backend\scripts\prepare_dataset.py
.\.venv\Scripts\python.exe -m pytest tests -v
```

The preparation script validates the schema, selects leakage-safe features, performs a stratified 80/20 split with `random_state=42`, fits preprocessing only on training data, transforms both partitions, verifies class distributions, and serializes artifacts.

## 13. Limitations

1. **Synthetic dataset:** Findings may not generalize to real industrial equipment.
2. **No verified chronology:** The file has no timestamp or trustworthy operating-history key; temporal validation is not established.
3. **Label consistency:** The EDA found 27 mismatches between `Machine failure` and the any-mode union; original labels are preserved, not repaired.
4. **Class imbalance:** The failure class remains rare; preprocessing alone does not solve evaluation or threshold selection.
5. **No model evidence:** This task does not train models or report predictive performance.
6. **Optional resampling:** Random oversampling is available but not applied by default; SMOTE is only documented as a future optional experiment.
7. **Identifier alias:** The CSV uses `UDI`; `UID` is excluded defensively if present, but schema validation expects the official CSV column names.

## 14. Conclusion

Task 3 implements a reusable, testable, leakage-safe preprocessing pipeline for the AI4I 2020 dataset. It selects six predictive features, excludes identifiers and failure-mode labels, separates the primary target, performs a reproducible stratified 80/20 split, fits transformations only on training data, and serializes artifacts for future tree-based models. All 26 pytest tests passed. No model training or next-phase development was started.