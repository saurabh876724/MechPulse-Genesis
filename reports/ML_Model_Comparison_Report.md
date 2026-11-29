# MechPulse Genesis — ML Model Comparison Report

- **Project:** MechPulse Genesis
- **Application:** MechPulse AI
- **Tagline:** Predict Failures. Prevent Downtime. Improve Performance.
- **Task:** 4 — Machine Failure Prediction Engine
- **Training date:** 29 November 2026
- **Dataset:** AI4I 2020 Predictive Maintenance Dataset
- **Target:** `Machine failure`

## 1. Introduction

This report documents the implementation, tuning, evaluation, and selection of two supervised machine learning models for predicting machine failure in the AI4I 2020 dataset:

1. **Random Forest Classifier**
2. **XGBoost Classifier**

Both models reuse the leakage-safe preprocessing developed in Task 3. Hyperparameters, the preferred model, and decision thresholds are selected using an inner validation partition created only from the outer training data. The outer test partition is reserved for final evaluation.

No simulator, Isolation Forest, Gemini integration, RAG system, React frontend, or maintenance recommendation engine is included in this task. The results are experimental evidence from a synthetic dataset and are not a claim of production readiness.

## 2. Dataset description

| Property | Value |
|---|---|
| Dataset | AI4I 2020 Predictive Maintenance Dataset |
| Official source | [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset) |
| DOI | [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C) |
| License | CC BY 4.0 |
| Raw file | `backend/data/raw/ai4i2020.csv` |
| SHA-256 | `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e` |
| Rows | 10,000 |
| Columns | 14 |
| Missing cells | 0 |
| Duplicate rows | 0 |
| Failure records | 339 |
| Normal records | 9,661 |
| Failure prevalence | 3.39% |
| Synthetic dataset | Yes |

The dataset contains sensor measurements and quality variants but no verified timestamp or trustworthy machine chronology. Row order is therefore not treated as a temporal sequence. The original CSV is preserved unchanged and excluded from Git.

## 3. Preprocessing methodology

The same preprocessing contract established in Task 3 is serialized inside each final model pipeline.

### 3.1 Numerical features

- Median imputation using `SimpleImputer(strategy="median")`.
- No scaling or standardization.
- Scaling is unnecessary for Random Forest and XGBoost tree splits.
- Imputation statistics are learned from training data only.

### 3.2 Categorical feature

- `Type` is imputed with the training mode using `SimpleImputer(strategy="most_frequent")`.
- One-hot encoding uses `OneHotEncoder(handle_unknown="ignore", sparse_output=False)`.
- Known categories produce `Type_H`, `Type_L`, and `Type_M`.
- An unseen future category produces all-zero categorical columns rather than an error.

### 3.3 Pipeline structure

Each saved artifact is a complete scikit-learn `Pipeline` with:

```text
Pipeline
├── preprocessor: ColumnTransformer
│   ├── numerical: median imputer
│   └── categorical: mode imputer + one-hot encoder
└── classifier: RandomForestClassifier or XGBClassifier
```

This ensures that loading a model also loads the exact preprocessing transformations used during training. `remainder="drop"` prevents unrelated columns from entering the model.

## 4. Feature selection

### 4.1 Predictive inputs

| Feature | Type | Unit / interpretation |
|---|---|---|
| Type | Categorical | L / M / H quality variant |
| Air temperature [K] | Numerical | Kelvin |
| Process temperature [K] | Numerical | Kelvin |
| Rotational speed [rpm] | Numerical | rpm |
| Torque [Nm] | Numerical | Newton metres |
| Tool wear [min] | Numerical | minutes |

### 4.2 Processed model matrix

The six raw inputs become eight model-ready columns:

1. Air temperature [K]
2. Process temperature [K]
3. Rotational speed [rpm]
4. Torque [Nm]
5. Tool wear [min]
6. Type_H
7. Type_L
8. Type_M

### 4.3 Excluded columns

| Column | Reason |
|---|---|
| UDI / UID | Unit identifier, not a predictive measurement |
| Product ID | Identifier that duplicates Type information and risks identifier leakage |
| TWF | Failure-generation label; target leakage risk |
| HDF | Failure-generation label; target leakage risk |
| PWF | Failure-generation label; target leakage risk |
| OSF | Failure-generation label; target leakage risk |
| RNF | Failure-generation label; target leakage risk |
| Machine failure | Target, separated from predictive inputs |

Failure-mode columns remain available for exploratory analysis through the existing Task 3 helper, but they are never passed to either classifier.

## 5. Class imbalance handling

| Partition | Total | Normal (0) | Failure (1) | Failure % | Normal : failure |
|---|---:|---:|---:|---:|---:|
| Full dataset | 10,000 | 9,661 | 339 | 3.390% | 28.499 : 1 |
| Outer training | 8,000 | 7,729 | 271 | 3.388% | 28.520 : 1 |
| Inner fit | 6,400 | 6,183 | 217 | 3.391% | 28.493 : 1 |
| Inner validation | 1,600 | 1,546 | 54 | 3.375% | 28.630 : 1 |
| Outer test | 2,000 | 1,932 | 68 | 3.400% | 28.412 : 1 |

Two training-only class weighting strategies are used:

- **Random Forest:** `class_weight="balanced"`.
- **XGBoost:** `scale_pos_weight = normal_count / failure_count`, calculated from the applicable training partition.

The XGBoost value is **28.493087557603687** during inner tuning and **28.52029520295203** for the final fit on all 8,000 outer-training rows.

No SMOTE and no random oversampling are applied. The untouched test distribution is never resampled. Accuracy is reported but is not used as the main selection criterion because a normal-only baseline would already score approximately 96.61% accuracy.

## 6. Random Forest implementation

### 6.1 Classifier configuration

| Parameter | Final value |
|---|---|
| `n_estimators` | 200 |
| `max_depth` | `None` |
| `min_samples_split` | 2 |
| `min_samples_leaf` | 1 |
| `max_features` | `sqrt` |
| `class_weight` | `balanced` |
| `criterion` | `gini` |
| `bootstrap` | `True` |
| `random_state` | 42 |
| `n_jobs` | -1 |

### 6.2 Tuning

Eight predefined configurations were evaluated on the inner fit/validation split. The search varied tree count, maximum depth, minimum split size, minimum leaf size, and class-weight mode.

The selected configuration maximized the predefined model-selection key. It was then refitted on all 8,000 outer-training rows.

### 6.3 Inner-validation results

The threshold **0.0950** was selected from inner-validation probabilities using the documented recall-preferring F1 rule.

| Metric | Value |
|---|---:|
| Accuracy | 0.943750 |
| Precision | 0.361538 |
| Recall | 0.870370 |
| F1-score | 0.510870 |
| ROC-AUC | 0.964089 |
| PR-AUC | 0.736008 |
| Confusion matrix | `[[1463, 83], [7, 47]]` |

### 6.4 Visualization

![Random Forest confusion matrix](figures/11_random_forest_confusion_matrix.png)

## 7. XGBoost implementation

### 7.1 CPU-compatible configuration

| Parameter | Final value |
|---|---|
| `objective` | `binary:logistic` |
| `eval_metric` | `logloss` |
| `n_estimators` | 300 |
| `max_depth` | 4 |
| `learning_rate` | 0.05 |
| `subsample` | 0.8 |
| `colsample_bytree` | 1.0 |
| `scale_pos_weight` | 28.52029520295203 |
| `tree_method` | `hist` |
| `device` | `cpu` |
| `random_state` | 42 |
| `n_jobs` | -1 |

The installed dependency is `xgboost-cpu==2.1.4`. No CUDA configuration is required or performed.

### 7.2 Tuning

Eight predefined configurations were evaluated on the inner fit/validation split. The search varied boosting rounds, tree depth, learning rate, row subsampling, and column subsampling.

The selected configuration maximized the predefined model-selection key. The final pipeline was then refitted on all 8,000 outer-training rows using the final training-only `scale_pos_weight`.

### 7.3 Inner-validation results

The threshold **0.28988516330718994** was selected from inner-validation probabilities using the documented recall-preferring F1 rule.

| Metric | Value |
|---|---:|
| Accuracy | 0.946875 |
| Precision | 0.376000 |
| Recall | 0.870370 |
| F1-score | 0.525140 |
| ROC-AUC | 0.976690 |
| PR-AUC | 0.769151 |
| Confusion matrix | `[[1468, 78], [7, 47]]` |

### 7.4 Visualization

![XGBoost confusion matrix](figures/12_xgboost_confusion_matrix.png)

## 8. Evaluation methodology

### 8.1 Partition design

| Stage | Rows | Purpose |
|---|---:|---|
| Outer training | 8,000 | Available for inner tuning and final model fitting |
| Inner fit | 6,400 | Preprocessing fitting and classifier fitting during tuning |
| Inner validation | 1,600 | Hyperparameter, model, and threshold selection |
| Outer test | 2,000 | Final evaluation only |

The outer split is stratified by `Machine failure`, uses `test_size=0.2`, and uses `random_state=42`. The inner split is created from the outer training indices only, is stratified, and also uses `random_state=42`.

### 8.2 Metrics

All metrics are computed for the failure class except accuracy, which is computed across both classes:

- **Accuracy:** overall correct predictions.
- **Precision:** among predicted failures, the fraction that were failures.
- **Recall:** among actual failures, the fraction detected.
- **F1-score:** harmonic mean of precision and recall.
- **ROC-AUC:** threshold-independent discrimination across all thresholds.
- **PR-AUC / average precision:** ranking performance with emphasis on the rare failure class.
- **Confusion matrix:** `[[TN, FP], [FN, TP]]`.

### 8.3 Selection rules

- **Primary criterion:** inner-validation PR-AUC.
- **Tie-break order:** inner-validation recall, F1-score, precision.
- **Threshold rule:** maximize inner-validation F1 while preferring recall at least 0.80; break ties by recall, then precision.
- **Not used for selection:** accuracy and outer-test results.

The outer test set is not used for preprocessing fitting, hyperparameter tuning, threshold selection, or model selection.

## 9. Confusion matrices

Final evaluation uses each model's validation-selected threshold and the untouched 2,000-row outer test set.

| Model | TN | FP | FN | TP | Recall | False alarms |
|---|---:|---:|---:|---:|---:|---:|
| Random Forest | 1,844 | 88 | 8 | 60 | 0.882353 | 88 |
| XGBoost | 1,841 | 91 | 8 | 60 | 0.882353 | 91 |

Both models detect **60 of 68 failures** and miss the same **8 failures** at their selected thresholds. Random Forest produces three fewer false positives than XGBoost on the final test set.

## 10. Model comparison

### 10.1 Untouched test-set metrics

| Metric | Random Forest | XGBoost |
|---|---:|---:|
| Accuracy | 0.952000 | 0.950500 |
| Precision | 0.405405 | 0.397351 |
| Recall | 0.882353 | 0.882353 |
| F1-score | 0.555556 | 0.547945 |
| ROC-AUC | 0.964073 | 0.972971 |
| PR-AUC | 0.772695 | 0.814430 |
| False positives | 88 | 91 |
| False negatives | 8 | 8 |

XGBoost has higher threshold-independent ROC-AUC and PR-AUC. Random Forest has slightly higher threshold-dependent precision, F1-score, and accuracy. Both models have identical recall and identical failure confusion counts.

These test metrics are reported for final evaluation only; they do not change the selected model.

### 10.2 Metric comparison

![Metric comparison](figures/13_model_metric_comparison.png)

### 10.3 Precision–recall behavior

![Precision-recall curves](figures/14_precision_recall_curves.png)

XGBoost maintains higher average precision across much of the recall range. As recall approaches 1.0, precision falls sharply because the remaining predictions include many false positives.

### 10.4 ROC behavior

![ROC curves](figures/15_roc_curves.png)

Both models show strong threshold-independent discrimination relative to chance. XGBoost's test ROC-AUC is higher, although the visual difference in the high-recall region is modest.

## 11. Feature importance

### 11.1 Random Forest impurity-based importance

| Feature | Importance |
|---|---:|
| Rotational speed [rpm] | 0.309927 |
| Torque [Nm] | 0.292754 |
| Tool wear [min] | 0.200449 |
| Air temperature [K] | 0.103700 |
| Process temperature [K] | 0.073200 |
| Type_L | 0.009904 |
| Type_M | 0.006288 |
| Type_H | 0.003777 |

### 11.2 XGBoost gain-based importance

| Feature | Importance |
|---|---:|
| Torque [Nm] | 0.270856 |
| Rotational speed [rpm] | 0.259974 |
| Tool wear [min] | 0.208382 |
| Air temperature [K] | 0.089279 |
| Type_M | 0.059240 |
| Process temperature [K] | 0.054769 |
| Type_L | 0.034705 |
| Type_H | 0.022795 |

### 11.3 Comparison and interpretation

![Feature importance comparison](figures/16_feature_importance_comparison.png)

Both models emphasize **torque, rotational speed, and tool wear**. Random Forest ranks rotational speed first, while XGBoost ranks torque first. The quality-type indicators receive greater total weight in XGBoost than in Random Forest.

These are model-specific importance measures, not causal effects. Impurity-based importance can favor features with more possible split points, and gain-based importance can distribute importance differently. Neither measure proves that changing a feature will change failure risk.

## 12. Selected model and justification

### Selected model: XGBoost

XGBoost is selected because it achieved the highest **inner-validation PR-AUC**:

| Inner-validation criterion | Random Forest | XGBoost | Preferred |
|---|---:|---:|---|
| PR-AUC | 0.736008 | 0.769151 | XGBoost |
| Recall | 0.870370 | 0.870370 | Tie |
| F1-score | 0.510870 | 0.525140 | XGBoost |
| Precision | 0.361538 | 0.376000 | XGBoost |

The decision follows the selection rule defined before final test evaluation. Accuracy and outer-test metrics did not influence the choice.

The selection does **not** imply that XGBoost dominates every test metric. Random Forest has slightly higher test precision and F1-score and produces three fewer false alarms. XGBoost's advantage is its stronger validation and test ranking performance, especially PR-AUC, which is well suited to an imbalanced failure-detection problem.

The selected decision threshold is **0.28988516330718994**, derived from inner validation rather than from the test set. Deploying or changing this threshold would require a separate, validated discussion of maintenance costs and acceptable false-alarm rates.

## 13. Limitations

1. **Synthetic data:** Performance on this dataset does not establish performance on real industrial equipment.
2. **No verified chronology:** Temporal ordering, time-based validation, and future-machine generalization are not established.
3. **Single split:** Results depend on one outer split and one inner validation split; uncertainty intervals and repeated cross-validation are not reported.
4. **Validation reuse:** The inner validation partition is used for both hyperparameter selection and threshold selection, so its metrics may be optimistic.
5. **Class imbalance:** Failure prevalence is 3.39%, and both models generate substantial false-positive counts at recall-oriented thresholds.
6. **Missed failures:** Both models miss 8 of 68 test failures; false-negative consequences are not quantified.
7. **Costs not modeled:** False alarms, missed failures, and maintenance interventions do not have explicit real-world cost labels.
8. **No temporal or external validation:** There is no test on later time periods, other machines, or independently collected real data.
9. **Importance is not causation:** Feature-importance values describe model behavior, not physical failure mechanisms.
10. **Dataset label consistency:** Earlier EDA identified 27 mismatches between `Machine failure` and the union of failure-mode labels. Original labels are preserved rather than repaired.
11. **No production claim:** API integration, monitoring, drift detection, retraining, calibration, and operational approval are outside this task.

## 14. Conclusion

Task 4 implements and evaluates two complete failure-prediction pipelines using the Task 3 leakage-safe preprocessing contract. Random Forest and CPU-compatible XGBoost are tuned on training-derived validation data, refitted on the outer training partition, serialized with preprocessing, and evaluated once on the untouched test set.

XGBoost is selected by the predefined inner-validation PR-AUC criterion. On the final test set, both models detect 60 of 68 failures and miss 8. XGBoost achieves ROC-AUC **0.972971** and PR-AUC **0.814430**; Random Forest achieves ROC-AUC **0.964073** and PR-AUC **0.772695** with slightly higher threshold-dependent F1-score.

The full test suite completed with **58 passed, 0 failed, and 0 skipped**. The model notebook executed all 8 code cells without errors. Saved model pipelines reload successfully and reproduce the recorded test metrics.

These results support further experimentation, not production deployment. Future work should evaluate repeated or cross-validated splits, calibration, explicit false-alarm and missed-failure costs, and independently collected real machine data.

### 14.1 Reproduction

From the existing project virtual environment:

```powershell
.\.venv\Scripts\python.exe backend\scripts\train_models.py
.\.venv\Scripts\python.exe -m pytest tests -v
```

### 14.2 Model artifacts

Generated local artifacts are intentionally excluded from Git:

| Artifact | Purpose |
|---|---|
| `backend/trained_models/random_forest_model.joblib` | Complete fitted Random Forest pipeline |
| `backend/trained_models/xgboost_model.joblib` | Complete fitted CPU XGBoost pipeline |
| `backend/trained_models/model_metadata.json` | Provenance, split indices, configurations, thresholds, metrics, and importances |

### 14.3 Recorded dependency versions

| Dependency | Version |
|---|---|
| scikit-learn | 1.7.2 |
| xgboost-cpu | 2.1.4 |
| NumPy | 1.26.4 |
| pandas | 2.2.3 |
| pytest | 8.3.4 |
