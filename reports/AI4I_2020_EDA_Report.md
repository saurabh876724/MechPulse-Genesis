# MechPulse Genesis — AI4I 2020 EDA Report

**Project:** MechPulse Genesis

**Application:** MechPulse AI

**Tagline:** Predict Failures. Prevent Downtime. Improve Performance.

This report documents Task 2: reproducible exploration of the AI4I 2020 Predictive Maintenance Dataset. It performs descriptive analysis only; no model training, predictions, simulator, endpoint, or RAG implementation is included.

## 1. Dataset source

- **Official source:** [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
- **Official archive:** [Dataset ZIP](https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip)
- **DOI:** [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C)
- **License:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Local raw file:** `backend/data/raw/ai4i2020.csv`
- **SHA-256:** `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e`
- **Original file size:** 522,048 bytes (509.81 KiB)
- **Reproduction (PowerShell):** `.venv\Scripts\python.exe backend\scripts\download_ai4i2020.py`. The script validates the archive schema and refuses to overwrite an existing raw CSV.
- **Provenance:** The original CSV is downloaded unchanged and intentionally excluded from Git. All reported values are computed from this CSV; where repository narrative summaries differ, the CSV-derived values take precedence.

## 2. Dataset description

The UCI repository describes AI4I 2020 as a **synthetic** multivariate dataset that reflects predictive-maintenance patterns encountered in industry. It contains sensor-style measurements, product-quality information, a primary machine-failure label, and five failure-mode labels. The file provides no timestamp or verified per-machine operating-history key, so row order is not interpreted as confirmed chronology.

## 3. Dataset structure

- **Rows:** 10,000
- **Columns:** 14
- **Dataset size on disk:** 522,048 bytes (509.81 KiB)
- **In-memory DataFrame size:** 2,170,128 bytes

### Column names, roles, meanings, and units

| Column                  | Role                | Meaning                                                  | Unit / type   | Modelling guidance                                   |
|:------------------------|:--------------------|:---------------------------------------------------------|:--------------|:-----------------------------------------------------|
| UDI                     | Identifier          | Unit identifier                                          | Index         | Exclude from predictive features                     |
| Product ID              | Identifier          | L/M/H product quality variant plus serial number         | Category      | Exclude from predictive features                     |
| Type                    | Categorical feature | L = low, M = medium, H = high product quality variant    | Category      | Candidate feature; inspect encoding                  |
| Air temperature [K]     | Numerical feature   | Ambient air temperature near the process                 | K             | Candidate feature                                    |
| Process temperature [K] | Numerical feature   | Temperature of the manufacturing process                 | K             | Candidate feature; correlated with air temperature   |
| Rotational speed [rpm]  | Numerical feature   | Rotational speed of the process spindle                  | rpm           | Candidate feature                                    |
| Torque [Nm]             | Numerical feature   | Torque applied by the spindle                            | N·m           | Candidate feature                                    |
| Tool wear [min]         | Numerical feature   | Accumulated tool usage/wear in the synthetic process     | min           | Candidate feature; interpret within synthetic design |
| Machine failure         | Primary target      | Primary binary failure indicator supplied by the dataset | Binary        | Target only                                          |
| TWF                     | Failure-mode label  | Tool wear failure                                        | Binary        | Potential target leakage if used as a feature        |
| HDF                     | Failure-mode label  | Heat dissipation failure                                 | Binary        | Potential target leakage if used as a feature        |
| PWF                     | Failure-mode label  | Power failure                                            | Binary        | Potential target leakage if used as a feature        |
| OSF                     | Failure-mode label  | Overstrain failure                                       | Binary        | Potential target leakage if used as a feature        |
| RNF                     | Failure-mode label  | Random failure                                           | Binary        | Potential target leakage if used as a feature        |

`UDI` is the identifier name in the original CSV; UCI metadata calls the same identifier `UID`. Both `UDI` and `Product ID` are identifiers, not ordinary predictive features.

### Observed pandas data types

| position   | column                  | pandas_dtype   | non_null_count   | missing_count   | unique_values   |
|:-----------|:------------------------|:---------------|:-----------------|:----------------|:----------------|
| 1          | UDI                     | int64          | 10,000           | 0               | 10,000          |
| 2          | Product ID              | object         | 10,000           | 0               | 10,000          |
| 3          | Type                    | object         | 10,000           | 0               | 3               |
| 4          | Air temperature [K]     | float64        | 10,000           | 0               | 93              |
| 5          | Process temperature [K] | float64        | 10,000           | 0               | 82              |
| 6          | Rotational speed [rpm]  | int64          | 10,000           | 0               | 941             |
| 7          | Torque [Nm]             | float64        | 10,000           | 0               | 577             |
| 8          | Tool wear [min]         | int64          | 10,000           | 0               | 246             |
| 9          | Machine failure         | int64          | 10,000           | 0               | 2               |
| 10         | TWF                     | int64          | 10,000           | 0               | 2               |
| 11         | HDF                     | int64          | 10,000           | 0               | 2               |
| 12         | PWF                     | int64          | 10,000           | 0               | 2               |
| 13         | OSF                     | int64          | 10,000           | 0               | 2               |
| 14         | RNF                     | int64          | 10,000           | 0               | 2               |

### Sample records

| UDI   | Product ID   | Type   | Air temperature [K]   | Process temperature [K]   | Rotational speed [rpm]   | Torque [Nm]   | Tool wear [min]   | Machine failure   | TWF   | HDF   | PWF   | OSF   | RNF   |
|:------|:-------------|:-------|:----------------------|:--------------------------|:-------------------------|:--------------|:------------------|:------------------|:------|:------|:------|:------|:------|
| 1     | M14860       | M      | 298.100               | 308.600                   | 1,551                    | 42.800        | 0                 | 0                 | 0     | 0     | 0     | 0     | 0     |
| 2     | L47181       | L      | 298.200               | 308.700                   | 1,408                    | 46.300        | 3                 | 0                 | 0     | 0     | 0     | 0     | 0     |
| 3     | L47182       | L      | 298.100               | 308.500                   | 1,498                    | 49.400        | 5                 | 0                 | 0     | 0     | 0     | 0     | 0     |
| 4     | L47183       | L      | 298.200               | 308.600                   | 1,433                    | 39.500        | 7                 | 0                 | 0     | 0     | 0     | 0     | 0     |
| 5     | L47184       | L      | 298.200               | 308.700                   | 1,408                    | 40.000        | 9                 | 0                 | 0     | 0     | 0     | 0     | 0     |
| 6     | M14865       | M      | 298.100               | 308.600                   | 1,425                    | 41.900        | 11                | 0                 | 0     | 0     | 0     | 0     | 0     |
| 7     | L47186       | L      | 298.100               | 308.600                   | 1,558                    | 42.400        | 14                | 0                 | 0     | 0     | 0     | 0     | 0     |
| 8     | L47187       | L      | 298.100               | 308.600                   | 1,527                    | 40.200        | 16                | 0                 | 0     | 0     | 0     | 0     | 0     |
| 9     | M14868       | M      | 298.300               | 308.700                   | 1,667                    | 28.600        | 18                | 0                 | 0     | 0     | 0     | 0     | 0     |
| 10    | M14869       | M      | 298.500               | 309.000                   | 1,741                    | 28.000        | 21                | 0                 | 0     | 0     | 0     | 0     | 0     |

### Machine Type distribution

| Type   | count   | percentage   |
|:-------|:--------|:-------------|
| H      | 1,003   | 10.03        |
| L      | 6,000   | 60.00        |
| M      | 2,997   | 29.97        |

### Numerical statistical summary

| feature                 | count   | mean     | std     | min      | 25%      | 50%      | 75%      | max      |
|:------------------------|:--------|:---------|:--------|:---------|:---------|:---------|:---------|:---------|
| Air temperature [K]     | 10,000  | 300.005  | 2.000   | 295.300  | 298.300  | 300.100  | 301.500  | 304.500  |
| Process temperature [K] | 10,000  | 310.006  | 1.484   | 305.700  | 308.800  | 310.100  | 311.100  | 313.800  |
| Rotational speed [rpm]  | 10,000  | 1538.776 | 179.284 | 1168.000 | 1423.000 | 1503.000 | 1612.000 | 2886.000 |
| Torque [Nm]             | 10,000  | 39.987   | 9.969   | 3.800    | 33.200   | 40.100   | 46.800   | 76.600   |
| Tool wear [min]         | 10,000  | 107.951  | 63.654  | 0.000    | 53.000   | 108.000  | 162.000  | 253.000  |
| Machine failure         | 10,000  | 0.034    | 0.181   | 0.000    | 0.000    | 0.000    | 0.000    | 1.000    |

## 4. Data quality findings

- **Missing cells:** 0
- **Fully duplicated rows:** 0
- **Duplicated UDI values:** 0
- **Duplicated Product ID values:** 0
- **Unique Type values:** H, L, M
- **Target/mode union mismatches:** 27

### Missing-value audit

| column                  | missing_count   | missing_percentage   |
|:------------------------|:----------------|:---------------------|
| UDI                     | 0               | 0.00                 |
| Product ID              | 0               | 0.00                 |
| Type                    | 0               | 0.00                 |
| Air temperature [K]     | 0               | 0.00                 |
| Process temperature [K] | 0               | 0.00                 |
| Rotational speed [rpm]  | 0               | 0.00                 |
| Torque [Nm]             | 0               | 0.00                 |
| Tool wear [min]         | 0               | 0.00                 |
| Machine failure         | 0               | 0.00                 |
| TWF                     | 0               | 0.00                 |
| HDF                     | 0               | 0.00                 |
| PWF                     | 0               | 0.00                 |
| OSF                     | 0               | 0.00                 |
| RNF                     | 0               | 0.00                 |

### Declared type, domain, and identifier checks

| Column                  | Check                | Issue count   | Passed   |
|:------------------------|:---------------------|:--------------|:---------|
| UDI                     | integer-compatible   | 0             | True     |
| Rotational speed [rpm]  | integer-compatible   | 0             | True     |
| Tool wear [min]         | integer-compatible   | 0             | True     |
| Machine failure         | integer-compatible   | 0             | True     |
| TWF                     | integer-compatible   | 0             | True     |
| HDF                     | integer-compatible   | 0             | True     |
| PWF                     | integer-compatible   | 0             | True     |
| OSF                     | integer-compatible   | 0             | True     |
| RNF                     | integer-compatible   | 0             | True     |
| Air temperature [K]     | finite numeric       | 0             | True     |
| Process temperature [K] | finite numeric       | 0             | True     |
| Torque [Nm]             | finite numeric       | 0             | True     |
| Machine failure         | binary 0/1           | 0             | True     |
| TWF                     | binary 0/1           | 0             | True     |
| HDF                     | binary 0/1           | 0             | True     |
| PWF                     | binary 0/1           | 0             | True     |
| OSF                     | binary 0/1           | 0             | True     |
| RNF                     | binary 0/1           | 0             | True     |
| Air temperature [K]     | strictly positive    | 0             | True     |
| Process temperature [K] | strictly positive    | 0             | True     |
| Torque [Nm]             | strictly positive    | 0             | True     |
| Rotational speed [rpm]  | strictly positive    | 0             | True     |
| Tool wear [min]         | non-negative         | 0             | True     |
| UDI                     | unique identifier    | 0             | True     |
| Product ID              | unique identifier    | 0             | True     |
| Type                    | allowed values L/M/H | 0             | True     |

### Target-label consistency

24 records have multiple active failure modes. The any-mode union contains 348 records and differs from `Machine failure` on **27 rows**: 18 have `RNF=1` with `Machine failure=0`, and 9 have `Machine failure=1` with all five mode labels equal to 0. These original labels are preserved, not repaired.

No records were removed, imputed, deduplicated, or altered.

## 5. Statistical analysis

### Numerical feature distributions

| Feature                 | count   | mean     | std     | min      | 1%       | 5%       | 25%      | 50%      | 75%      | 95%      | 99%      | max      |
|:------------------------|:--------|:---------|:--------|:---------|:---------|:---------|:---------|:---------|:---------|:---------|:---------|:---------|
| Air temperature [K]     | 10,000  | 300.005  | 2.000   | 295.300  | 295.900  | 297.100  | 298.300  | 300.100  | 301.500  | 303.500  | 304.100  | 304.500  |
| Process temperature [K] | 10,000  | 310.006  | 1.484   | 305.700  | 306.600  | 307.700  | 308.800  | 310.100  | 311.100  | 312.500  | 313.200  | 313.800  |
| Rotational speed [rpm]  | 10,000  | 1538.776 | 179.284 | 1168.000 | 1275.000 | 1332.000 | 1423.000 | 1503.000 | 1612.000 | 1868.050 | 2188.010 | 2886.000 |
| Torque [Nm]             | 10,000  | 39.987   | 9.969   | 3.800    | 16.700   | 23.500   | 33.200   | 40.100   | 46.800   | 56.100   | 62.800   | 76.600   |
| Tool wear [min]         | 10,000  | 107.951  | 63.654  | 0.000    | 0.000    | 9.950    | 53.000   | 108.000  | 162.000  | 206.050  | 222.000  | 253.000  |

### Spread and distribution shape

| Feature                 | IQR     | skewness   | kurtosis   |
|:------------------------|:--------|:-----------|:-----------|
| Air temperature [K]     | 3.200   | 0.114      | -0.836     |
| Process temperature [K] | 2.300   | 0.015      | -0.500     |
| Rotational speed [rpm]  | 189.000 | 1.993      | 7.393      |
| Torque [Nm]             | 13.600  | -0.010     | -0.013     |
| Tool wear [min]         | 109.000 | 0.027      | -1.167     |

### Means, medians, and standard deviations by target

| Machine failure   | Feature                 | mean     | median   | std     |
|:------------------|:------------------------|:---------|:---------|:--------|
| 0                 | Air temperature [K]     | 299.974  | 300.000  | 1.991   |
| 0                 | Process temperature [K] | 309.996  | 310.000  | 1.487   |
| 0                 | Rotational speed [rpm]  | 1540.260 | 1507.000 | 167.395 |
| 0                 | Torque [Nm]             | 39.630   | 39.900   | 9.472   |
| 0                 | Tool wear [min]         | 106.694  | 107.000  | 62.946  |
| 1                 | Air temperature [K]     | 300.886  | 301.600  | 2.071   |
| 1                 | Process temperature [K] | 310.290  | 310.400  | 1.364   |
| 1                 | Rotational speed [rpm]  | 1496.487 | 1365.000 | 384.944 |
| 1                 | Torque [Nm]             | 50.168   | 53.700   | 16.374  |
| 1                 | Tool wear [min]         | 143.782  | 165.000  | 72.760  |

### Numerical features by machine Type

| Type   | Feature                 | count   | mean     | std     |
|:-------|:------------------------|:--------|:---------|:--------|
| H      | Air temperature [K]     | 1,003   | 299.867  | 2.022   |
| H      | Process temperature [K] | 1,003   | 309.926  | 1.489   |
| H      | Rotational speed [rpm]  | 1,003   | 1538.148 | 173.133 |
| H      | Torque [Nm]             | 1,003   | 39.838   | 9.642   |
| H      | Tool wear [min]         | 1,003   | 107.420  | 63.080  |
| L      | Air temperature [K]     | 6,000   | 300.016  | 1.987   |
| L      | Process temperature [K] | 6,000   | 310.012  | 1.475   |
| L      | Rotational speed [rpm]  | 6,000   | 1539.469 | 180.429 |
| L      | Torque [Nm]             | 6,000   | 39.997   | 10.012  |
| L      | Tool wear [min]         | 6,000   | 108.379  | 64.058  |
| M      | Air temperature [K]     | 2,997   | 300.029  | 2.017   |
| M      | Process temperature [K] | 2,997   | 310.019  | 1.498   |
| M      | Rotational speed [rpm]  | 2,997   | 1537.599 | 179.060 |
| M      | Torque [Nm]             | 2,997   | 40.017   | 9.992   |
| M      | Tool wear [min]         | 2,997   | 107.272  | 63.045  |

### Correlation among numerical measurements and target labels

| Feature                 | Air temperature [K]   | Process temperature [K]   | Rotational speed [rpm]   | Torque [Nm]   | Tool wear [min]   | Machine failure   |
|:------------------------|:----------------------|:--------------------------|:-------------------------|:--------------|:------------------|:------------------|
| Air temperature [K]     | 1.000                 | 0.876                     | 0.023                    | -0.014        | 0.014             | 0.083             |
| Process temperature [K] | 0.876                 | 1.000                     | 0.019                    | -0.014        | 0.013             | 0.036             |
| Rotational speed [rpm]  | 0.023                 | 0.019                     | 1.000                    | -0.875        | 0.000             | -0.044            |
| Torque [Nm]             | -0.014                | -0.014                    | -0.875                   | 1.000         | -0.003            | 0.191             |
| Tool wear [min]         | 0.014                 | 0.013                     | 0.000                    | -0.003        | 1.000             | 0.105             |
| Machine failure         | 0.083                 | 0.036                     | -0.044                   | 0.191         | 0.105             | 1.000             |

Correlation is descriptive association, not evidence of causation.

## 6. Target distribution

| Class       | Count   | Percentage   |
|:------------|:--------|:-------------|
| Normal (0)  | 9,661   | 96.61        |
| Failure (1) | 339     | 3.39         |

### Failure-mode labels

| Mode   | Meaning                  | Count   | Percentage of all records   | Percentage of failed records   |
|:-------|:-------------------------|:--------|:----------------------------|:-------------------------------|
| TWF    | Tool wear failure        | 46      | 0.46                        | 13.57                          |
| HDF    | Heat dissipation failure | 115     | 1.15                        | 33.92                          |
| PWF    | Power failure            | 95      | 0.95                        | 28.02                          |
| OSF    | Overstrain failure       | 98      | 0.98                        | 28.91                          |
| RNF    | Random failure           | 19      | 0.19                        | 5.60                           |

24 records have multiple active failure modes; therefore failure-mode counts are not mutually exclusive. The any-mode union equals the primary target on 9,973 of 10,000 rows (27 mismatches).

## 7. Class imbalance analysis

- **Normal records:** 9,661 (96.61%)
- **Failure records:** 339 (3.39%)
- **Normal : failure ratio:** 9,661 : 339 = **28.50 : 1**
- **Failure-mode counts:** TWF = 46, HDF = 115, PWF = 95, OSF = 98, RNF = 19

The minority failure class is rare. Future model evaluation should prioritize precision, recall, F1, PR-AUC, confusion matrices, and operating-cost considerations rather than accuracy alone. No resampling or class weighting is performed in Task 2.

## 8. Visualization findings

### Figure 1. Machine Failure Distribution

![Machine Failure Distribution](figures/01_machine_failure_distribution.png)

The primary target is dominated by normal records; counts and percentages are printed directly on the bars.

### Figure 2. Numerical Feature Distributions by Target

![Numerical Feature Distributions by Target](figures/02_feature_distributions.png)

All five numerical measurements are shown by target class to expose distribution shifts and differing scales.

### Figure 3. Temperature Distributions by Target

![Temperature Distributions by Target](figures/03_temperature_distribution.png)

Air and process temperatures are visualized separately in kelvin; overlap and class-dependent tail behaviour are visible without implying causation.

### Figure 4. Rotational Speed Distribution by Target

![Rotational Speed Distribution by Target](figures/04_rotational_speed_distribution.png)

Rotational speed is shown in rpm, stratified by the primary target.

### Figure 5. Torque Distribution by Target

![Torque Distribution by Target](figures/05_torque_distribution.png)

Torque is shown in N·m; the failed class has a visibly different spread, consistent with the calculated mean and median contrast.

### Figure 6. Tool Wear Distribution by Target

![Tool Wear Distribution by Target](figures/06_tool_wear_distribution.png)

Tool wear is shown in minutes and stratified by target; the tail is relevant to the TWF mode but is not causal proof.

### Figure 7. Failure-Mode Label Counts

![Failure-Mode Label Counts](figures/07_failure_mode_distribution.png)

Failure modes are counted independently and may overlap. HDF has the largest count (115) and RNF the smallest (19) in this file.

### Figure 8. Correlation Heatmap

![Correlation Heatmap](figures/08_correlation_heatmap.png)

Pearson correlations include the five numerical measurements and six target labels. UDI, Product ID, and categorical Type are excluded; associations do not prove causation.

### Figure 9. Standardized Numerical Feature Boxplots

![Standardized Numerical Feature Boxplots](figures/09_numerical_feature_boxplots.png)

Features are standardized only for a shared plotting scale. Boxplots compare target classes and expose medians, spread, and displayed outliers.

### Figure 10. Machine Type Distribution and Failure Prevalence

![Machine Type Distribution and Failure Prevalence](figures/10_machine_type_distribution.png)

The left panel shows L/M/H counts; the right panel shows within-Type failure prevalence so unequal Type sizes do not distort the comparison.

## 9. Feature observations

| Feature                 | Normal mean   | Failure mean   | Normal median   | Failure median   | Pearson r with target   |
|:------------------------|:--------------|:---------------|:----------------|:-----------------|:------------------------|
| Air temperature [K]     | 299.97        | 300.89         | 300.00          | 301.60           | 0.083                   |
| Process temperature [K] | 310.00        | 310.29         | 310.00          | 310.40           | 0.036                   |
| Rotational speed [rpm]  | 1540.26       | 1496.49        | 1507.00         | 1365.00          | -0.044                  |
| Torque [Nm]             | 39.63         | 50.17          | 39.90           | 53.70            | 0.191                   |
| Tool wear [min]         | 106.69        | 143.78         | 107.00          | 165.00           | 0.105                   |

- **Strongest absolute feature-target associations:** Torque [Nm] (r = 0.191); Tool wear [min] (r = 0.105); Air temperature [K] (r = 0.083); Rotational speed [rpm] (r = -0.044); Process temperature [K] (r = 0.036).
- **Largest absolute off-diagonal numeric correlation:** Air temperature [K] versus Process temperature [K] (r = 0.876).
- **Torque contrast:** Torque medians are 39.90 N·m for normal records and 53.70 N·m for failed records.
- **Machine Type contrast:**

| Type   | Failure percentage within Type   |
|:-------|:---------------------------------|
| H      | 2.09                             |
| L      | 3.92                             |
| M      | 2.77                             |

These comparisons describe the synthetic sample. They do not establish causal effects, production thresholds, or future predictive performance.

## 10. Limitations

1. **Synthetic dataset:** Results may not generalize to real machinery or production environments.
2. **No verified chronology:** No timestamp or trustworthy operating-history key is available; row order is not used as time evidence.
3. **Target leakage:** TWF, HDF, PWF, OSF, and RNF encode the synthetic failure-generation process and must not be used as ordinary predictors of Machine failure without explicit leakage review.
4. **Identifier leakage / encoding:** UID/UDI and Product ID are identifiers. Product ID already embeds the L/M/H quality variant, so duplicating Type from its prefix requires care.
5. **Label consistency:** The primary target is not exactly the union of the five mode labels in this file; the observed mismatches require an explicit modelling decision later.
6. **Class imbalance:** Accuracy can hide poor minority-class performance. Future evaluation needs failure-sensitive metrics and suitable validation.
7. **Correlation is not causation:** Distribution differences and correlations do not prove mechanisms.
8. **Exploration only:** No preprocessing, model fitting, hyperparameter tuning, prediction, simulator, or deployment assessment was performed.

## 11. Conclusions

The downloaded file contains 10,000 rows and 14 columns. Under the declared checks it has 0 missing cells, 0 fully duplicated rows, and unique UDI and Product ID values. Machine failure affects 339 records (3.39%), giving a 28.50:1 normal-to-failure imbalance. The EDA identifies 24 multi-mode failure rows and 27 target/mode union mismatches, and it highlights the leakage hazard represented by failure-mode labels. These findings provide an auditable starting point for later feature design and validation planning, not evidence of model readiness or real-world performance.

## 12. Dataset citation

> AI4I 2020 Predictive Maintenance Dataset [Dataset]. (2020). UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C.

Licensed under Creative Commons Attribution 4.0 International (CC BY 4.0). The source repository attributes the dataset to Stephan Matzka.

**Associated paper:** Matzka, S. (2020). *Explainable Artificial Intelligence for Predictive Maintenance Applications*. 2020 International Conference on Artificial Intelligence in Information and Communication (AIIC). [DOI: 10.1109/AI4I49448.2020.00023](https://doi.org/10.1109/AI4I49448.2020.00023).

## Appendix A. Reproduction environment

- Python: 3.10.0
- Interpreter: `C:\Users\Saurabh\OneDrive\Desktop\MechPulse\.venv\Scripts\python.exe`
- numpy==1.26.4
- pandas==2.2.3
- matplotlib==3.9.4
- seaborn==0.13.2
- tabulate==0.9.0
- nbformat==5.10.4
- nbclient==0.10.2
- ipykernel==6.29.5
- Notebook: `notebooks/01_ai4i_dataset_exploration.ipynb`
- Report generation: run all notebook cells using the existing project `.venv`.
- Git exclusion: the raw CSV is deliberately ignored and remains reproducible from the official archive.
