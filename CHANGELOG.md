# Changelog

## Unreleased

- Skip IQR outlier warnings for numeric flags whose finite values are all 0 or 1. Other checks still apply.

## 0.1.0 — 2026-12-20

- Analyze CSV paths and pandas DataFrames locally.
- Check missing values, duplicate rows, mixed types, constant features, numeric outliers, correlations, target copies and class imbalance.
- Generate HTML, JSON and PDF reports. Use an optional nonzero exit status for automated reviews.
- Include a small synthetic example and a reference report.
